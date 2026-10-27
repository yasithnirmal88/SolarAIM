"""Baseline rebuild from stored telemetry.

Every ``(string, bucket, hour, month)`` with at least one sample becomes a
cell. ``BASELINE_MIN_SAMPLES`` is applied by the lookup and the report, not
here. Versions are per plant. One application transaction inserts the new
version, makes it the only effective one, and prunes to the newest
``KEPT_VERSIONS``.
"""

import statistics
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.application.assets import SolarString
from app.models.application.baseline import BaselineProfile
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.baselines import BaselineRepository
from app.repositories.telemetry import BaselineSample, TelemetryRepository
from app.services.baseline.buckets import irradiance_bucket, local_hour, local_month

KEPT_VERSIONS = 3
_PRODUCING = "producing"


@dataclass(frozen=True)
class BaselineCell:
    string_id: uuid.UUID
    irradiance_bucket: int
    hour_of_day_local: int
    month: int
    expected_current_a: float
    p10_current_a: float
    p90_current_a: float
    sample_count: int


@dataclass(frozen=True)
class BaselineBuildReport:
    plant_id: uuid.UUID
    version: int | None
    built_from_start: datetime | None
    built_from_end: datetime | None
    samples_used: int
    cells_written: int
    strings_with_string_cells: int
    strings_insufficient: tuple[str, ...]
    # Monitored strings with no usable sample at all in the window: usually
    # no telemetry (not reported by the source), not a sampling shortfall.
    strings_without_samples: tuple[str, ...] = ()


def build_cells(
    samples: Iterable[BaselineSample], bucket_width: int, tz: str
) -> list[BaselineCell]:
    """Group samples into cells: median, p10, p90 (linear), and count."""
    groups: dict[tuple[uuid.UUID, int, int, int], list[float]] = defaultdict(list)
    for sample in samples:
        key = (
            sample.string_id,
            irradiance_bucket(sample.irradiance_w_m2, bucket_width),
            local_hour(sample.observed_at, tz),
            local_month(sample.observed_at, tz),
        )
        groups[key].append(sample.current_a)
    return [_cell(key, sorted(groups[key])) for key in sorted(groups)]


def _cell(key: tuple[uuid.UUID, int, int, int], currents: list[float]) -> BaselineCell:
    median = statistics.median(currents)
    if len(currents) == 1:
        p10 = p90 = median
    else:
        deciles = statistics.quantiles(currents, n=10, method="inclusive")
        p10, p90 = deciles[0], deciles[-1]
    return BaselineCell(*key, median, p10, p90, len(currents))


def select_samples(
    assets: AssetRepository,
    alerts: AlertRepository,
    telemetry: TelemetryRepository,
    plant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    min_irradiance: float,
    env_tolerance: timedelta,
) -> list[BaselineSample]:
    """Readings of the plant's monitored strings that may feed a baseline."""
    string_inverters = [
        (solar_string.id, solar_string.inverter_id)
        for solar_string in _plant_strings(assets, plant_id)
        if solar_string.monitored
    ]
    exclusions = alerts.exclusion_intervals(
        [string_id for string_id, _ in string_inverters], start, end
    )
    return telemetry.baseline_samples(
        string_inverters,
        plant_id=plant_id,
        start=start,
        end=end,
        min_irradiance=min_irradiance,
        env_tolerance=env_tolerance,
        inverter_status=_PRODUCING,
        exclusions=exclusions,
    )


def _plant_strings(assets: AssetRepository, plant_id: uuid.UUID) -> list[SolarString]:
    return [
        solar_string
        for inverter in assets.list_inverters(plant_id)
        for solar_string in assets.list_strings(inverter.id)
    ]


class BaselineBuilder:
    def __init__(
        self,
        application_session: Session,
        telemetry_session: Session,
        settings: Settings,
    ) -> None:
        self._application = application_session
        self._settings = settings
        self._assets = AssetRepository(application_session)
        self._alerts = AlertRepository(application_session)
        self._baselines = BaselineRepository(application_session)
        self._telemetry = TelemetryRepository(telemetry_session)

    def rebuild(
        self, plant_id: uuid.UUID, window_days: int | None = None
    ) -> BaselineBuildReport:
        plant = self._assets.get_plant(plant_id)
        if plant is None:
            raise ValueError(f"plant {plant_id} does not exist")
        if window_days is None:
            window_days = self._settings.baseline_window_days
        strings = _plant_strings(self._assets, plant_id)
        monitored = [solar_string for solar_string in strings if solar_string.monitored]
        end = self._telemetry.latest_string_observed_at(
            [solar_string.id for solar_string in monitored]
        )
        if end is None:
            return self._report(plant_id, None, None, None, [], [], monitored)
        start = end - timedelta(days=window_days)
        samples = select_samples(
            self._assets,
            self._alerts,
            self._telemetry,
            plant_id,
            start,
            end,
            min_irradiance=self._settings.baseline_min_irradiance_w_m2,
            env_tolerance=timedelta(
                minutes=self._settings.environment_match_tolerance_minutes
            ),
        )
        cells = build_cells(
            samples, self._settings.baseline_irradiance_bucket_w_m2, plant.timezone
        )
        if not cells:
            return self._report(plant_id, None, start, end, samples, [], monitored)
        version = self._write(cells, [s.id for s in strings], start, end)
        return self._report(plant_id, version, start, end, samples, cells, monitored)

    def _write(
        self,
        cells: list[BaselineCell],
        string_ids: list[uuid.UUID],
        start: datetime,
        end: datetime,
    ) -> int:
        built_at = datetime.now(UTC)
        try:
            version = self._baselines.latest_version(string_ids) + 1
            self._baselines.add_many(
                [
                    BaselineProfile(
                        string_id=cell.string_id,
                        irradiance_bucket=cell.irradiance_bucket,
                        hour_of_day_local=cell.hour_of_day_local,
                        month=cell.month,
                        version=version,
                        expected_current_a=cell.expected_current_a,
                        p10_current_a=cell.p10_current_a,
                        p90_current_a=cell.p90_current_a,
                        sample_count=cell.sample_count,
                        built_from_start=start,
                        built_from_end=end,
                        built_at=built_at,
                        effective=False,
                    )
                    for cell in cells
                ]
            )
            self._baselines.set_effective_version(version, string_ids)
            self._baselines.delete_versions_before(
                version - KEPT_VERSIONS + 1, string_ids
            )
            self._application.commit()
        except BaseException:
            self._application.rollback()
            raise
        return version

    def _report(
        self,
        plant_id: uuid.UUID,
        version: int | None,
        start: datetime | None,
        end: datetime | None,
        samples: list[BaselineSample],
        cells: list[BaselineCell],
        monitored: list[SolarString],
    ) -> BaselineBuildReport:
        minimum = self._settings.baseline_min_samples
        covered = {cell.string_id for cell in cells if cell.sample_count >= minimum}
        sampled = {sample.string_id for sample in samples}
        return BaselineBuildReport(
            plant_id=plant_id,
            version=version,
            built_from_start=start,
            built_from_end=end,
            samples_used=len(samples),
            cells_written=len(cells) if version is not None else 0,
            strings_with_string_cells=sum(1 for s in monitored if s.id in covered),
            strings_insufficient=tuple(
                sorted(s.code for s in monitored if s.id not in covered)
            ),
            strings_without_samples=tuple(
                sorted(s.code for s in monitored if s.id not in sampled)
            ),
        )
