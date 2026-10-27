"""String history, environment history, plant power history, and latest values.

Telemetry stays in the ingestion-owned store. Expected current comes from
one baseline lookup per plant per request. Environment irradiance is
memoised per distinct timestamp. This module does not call the source.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationError
from app.repositories.assets import AssetRepository
from app.repositories.telemetry import TelemetryRepository
from app.services.baseline.lookup import (
    BaselineLookup,
    ExpectedCurrent,
)

_MAX_RANGE = timedelta(days=7)
_MAX_YIELD_DAYS = 366


@dataclass(frozen=True)
class StringHistoryPoint:
    observed_at: datetime
    current_a: float
    voltage_v: float | None
    quality: str
    expected_current_a: float | None
    deviation_ratio: float | None


@dataclass(frozen=True)
class EnvironmentPoint:
    observed_at: datetime
    irradiance_w_m2: float | None
    ambient_temp_c: float | None
    module_temp_c: float | None
    wind_speed_ms: float | None


@dataclass(frozen=True)
class PlantReadingPoint:
    observed_at: datetime | None
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None


@dataclass(frozen=True)
class DailyYieldValue:
    day: date
    yield_kwh: float


@dataclass(frozen=True)
class PlantHistoryPoint:
    observed_at: datetime
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None


@dataclass(frozen=True)
class LatestPoint:
    string_id: uuid.UUID
    observed_at: datetime
    current_a: float
    voltage_v: float | None
    quality: str
    expected_current_a: float | None
    deviation_ratio: float | None


SnapshotState = Literal["live", "last_daylight", "none"]
SnapshotReason = Literal["outside_daylight", "no_baseline_for_hour"]

# How far back the heatmap looks for the last daylight cycle with baseline
# coverage, and how many candidate timestamps it tries before giving up.
_SNAPSHOT_LOOKBACK = timedelta(days=7)
_SNAPSHOT_MAX_CANDIDATES = 200


@dataclass(frozen=True)
class StringSnapshot:
    """Latest per-string values, or the last daylight cycle when the latest has none.

    ``state`` is ``live`` when at least one latest reading has a deviation
    ratio. Otherwise ``last_daylight`` returns readings from the most recent
    timestamp (within seven days) at which a baseline cell gave a ratio, and
    ``none`` returns no items. ``reason`` explains a non-live state.
    """

    state: SnapshotState
    reason: SnapshotReason | None
    as_of: datetime | None
    latest_observed_at: datetime | None
    latest_irradiance_w_m2: float | None
    items: list["LatestPoint"]


def _require_range(start: datetime, end: datetime) -> None:
    if end - start > _MAX_RANGE:
        raise ValidationError("range longer than 7 days")


def _expected(
    lookup: BaselineLookup,
    string_id: uuid.UUID,
    observed_at: datetime,
    current_a: float,
    irradiance: float | None,
) -> tuple[float | None, float | None]:
    found = lookup.expected(string_id, observed_at, irradiance)
    if not isinstance(found, ExpectedCurrent):
        return None, None
    expected = found.expected_current_a
    if expected == 0:
        return expected, None
    return expected, current_a / expected


class ReadingService:
    """History and latest readings, annotated with baseline expected current."""

    def __init__(
        self,
        application_session: Session,
        telemetry_session: Session,
        settings: Settings,
    ) -> None:
        self._application = application_session
        self._assets = AssetRepository(application_session)
        self._telemetry = TelemetryRepository(telemetry_session)
        self._settings = settings
        self._env_tolerance = timedelta(
            minutes=settings.environment_match_tolerance_minutes
        )

    def string_history(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[StringHistoryPoint]:
        solar_string = self._assets.get_string(string_id)
        if solar_string is None:
            raise NotFoundError(f"string {string_id} does not exist")
        inverter = self._assets.get_inverter(solar_string.inverter_id)
        if inverter is None:
            raise NotFoundError(f"string {string_id} does not exist")
        _require_range(start, end)
        rows = self._telemetry.string_readings_in_range(string_id, start, end)
        lookup = BaselineLookup(
            self._application, inverter.plant_id, self._settings
        )
        irradiance_at: dict[datetime, float | None] = {}
        points: list[StringHistoryPoint] = []
        for row in rows:
            irradiance = self._irradiance(
                inverter.plant_id, row.observed_at, irradiance_at
            )
            expected, ratio = _expected(
                lookup, string_id, row.observed_at, row.current_a, irradiance
            )
            points.append(
                StringHistoryPoint(
                    observed_at=row.observed_at,
                    current_a=row.current_a,
                    voltage_v=row.voltage_v,
                    quality=row.quality,
                    expected_current_a=expected,
                    deviation_ratio=ratio,
                )
            )
        return points

    def environment_history(
        self, plant_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[EnvironmentPoint]:
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        _require_range(start, end)
        rows = self._telemetry.environment_readings_in_range(plant_id, start, end)
        return [
            EnvironmentPoint(
                observed_at=row.observed_at,
                irradiance_w_m2=row.irradiance_w_m2,
                ambient_temp_c=row.ambient_temp_c,
                module_temp_c=row.module_temp_c,
                wind_speed_ms=row.wind_speed_ms,
            )
            for row in rows
        ]

    def latest(self, plant_id: uuid.UUID) -> list[LatestPoint]:
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        strings = self._assets.list_strings_for_plant(plant_id)
        rows = self._telemetry.latest_per_string(
            [solar_string.id for solar_string in strings]
        )
        by_string = {row.string_id: row for row in rows}
        lookup = BaselineLookup(self._application, plant_id, self._settings)
        irradiance_at: dict[datetime, float | None] = {}
        points: list[LatestPoint] = []
        for solar_string in strings:
            row = by_string.get(solar_string.id)
            if row is None:
                continue
            irradiance = self._irradiance(
                plant_id, row.observed_at, irradiance_at
            )
            expected, ratio = _expected(
                lookup,
                solar_string.id,
                row.observed_at,
                row.current_a,
                irradiance,
            )
            points.append(
                LatestPoint(
                    string_id=solar_string.id,
                    observed_at=row.observed_at,
                    current_a=row.current_a,
                    voltage_v=row.voltage_v,
                    quality=row.quality,
                    expected_current_a=expected,
                    deviation_ratio=ratio,
                )
            )
        return points

    def snapshot(self, plant_id: uuid.UUID) -> StringSnapshot:
        """Latest values when they can be judged; else the last daylight cycle."""
        latest = self.latest(plant_id)
        latest_at = max((point.observed_at for point in latest), default=None)
        latest_irradiance = (
            None
            if latest_at is None
            else self._irradiance(plant_id, latest_at, {})
        )
        if any(point.deviation_ratio is not None for point in latest):
            return StringSnapshot(
                "live", None, latest_at, latest_at, latest_irradiance, latest
            )
        if latest_at is None:
            return StringSnapshot("none", None, None, None, None, [])
        reason: SnapshotReason = (
            "outside_daylight"
            if latest_irradiance is None
            or latest_irradiance < self._settings.eval_min_irradiance_w_m2
            else "no_baseline_for_hour"
        )
        found = self._last_daylight(plant_id, latest_at)
        if not found:
            return StringSnapshot(
                "none", reason, None, latest_at, latest_irradiance, []
            )
        as_of = max(point.observed_at for point in found)
        return StringSnapshot(
            "last_daylight", reason, as_of, latest_at, latest_irradiance, found
        )

    def _last_daylight(
        self, plant_id: uuid.UUID, before: datetime
    ) -> list[LatestPoint]:
        strings = [
            solar_string
            for solar_string in self._assets.list_strings_for_plant(plant_id)
            if solar_string.monitored
        ]
        if not strings:
            return []
        lookup = BaselineLookup(self._application, plant_id, self._settings)
        minimum = self._settings.eval_min_irradiance_w_m2
        environment = self._telemetry.environment_readings_in_range(
            plant_id, before - _SNAPSHOT_LOOKBACK, before + timedelta(seconds=1)
        )
        candidates = [
            row
            for row in reversed(environment)
            if row.irradiance_w_m2 is not None and row.irradiance_w_m2 >= minimum
        ][:_SNAPSHOT_MAX_CANDIDATES]
        ids = [solar_string.id for solar_string in strings]
        for row in candidates:
            irradiance = row.irradiance_w_m2
            if not any(
                isinstance(
                    lookup.expected(string_id, row.observed_at, irradiance),
                    ExpectedCurrent,
                )
                for string_id in ids
            ):
                continue
            readings = self._telemetry.latest_per_string(
                ids,
                start=row.observed_at - self._env_tolerance,
                end=row.observed_at + self._env_tolerance + timedelta(seconds=1),
            )
            cache: dict[datetime, float | None] = {}
            points: list[LatestPoint] = []
            for reading in readings:
                reading_irradiance = self._irradiance(
                    plant_id, reading.observed_at, cache
                )
                expected, ratio = _expected(
                    lookup,
                    reading.string_id,
                    reading.observed_at,
                    reading.current_a,
                    reading_irradiance,
                )
                points.append(
                    LatestPoint(
                        string_id=reading.string_id,
                        observed_at=reading.observed_at,
                        current_a=reading.current_a,
                        voltage_v=reading.voltage_v,
                        quality=reading.quality,
                        expected_current_a=expected,
                        deviation_ratio=ratio,
                    )
                )
            if any(point.deviation_ratio is not None for point in points):
                order = {string_id: index for index, string_id in enumerate(ids)}
                return sorted(points, key=lambda point: order[point.string_id])
        return []

    def plant_reading(self, plant_id: uuid.UUID) -> PlantReadingPoint:
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        row = self._telemetry.latest_plant_reading(plant_id)
        if row is None:
            return PlantReadingPoint(None, None, None, None)
        return PlantReadingPoint(
            observed_at=row.observed_at,
            active_power_kw=row.active_power_kw,
            daily_yield_kwh=row.daily_yield_kwh,
            total_yield_kwh=row.total_yield_kwh,
        )

    def plant_history(
        self, plant_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[PlantHistoryPoint]:
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        _require_range(start, end)
        rows = self._telemetry.plant_readings_in_range(plant_id, start, end)
        return [
            PlantHistoryPoint(
                observed_at=row.observed_at,
                active_power_kw=row.active_power_kw,
                daily_yield_kwh=row.daily_yield_kwh,
                total_yield_kwh=row.total_yield_kwh,
            )
            for row in rows
        ]

    def daily_yield(
        self, plant_id: uuid.UUID, first_day: date, end_day: date
    ) -> list[DailyYieldValue]:
        """Yield per plant-local day in ``[first_day, end_day)``; days with no reading are absent."""
        plant = self._assets.get_plant(plant_id)
        if plant is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        if end_day <= first_day:
            raise ValidationError("to must be after from")
        if (end_day - first_day).days > _MAX_YIELD_DAYS:
            raise ValidationError(f"range longer than {_MAX_YIELD_DAYS} days")
        zone = ZoneInfo(plant.timezone)
        start = datetime.combine(first_day, time(), tzinfo=zone)
        end = datetime.combine(end_day, time(), tzinfo=zone)
        rows = self._telemetry.daily_yield_in_range(plant_id, start, end, plant.timezone)
        return [DailyYieldValue(day=day, yield_kwh=total) for day, total in rows]

    def _irradiance(
        self,
        plant_id: uuid.UUID,
        observed_at: datetime,
        cache: dict[datetime, float | None],
    ) -> float | None:
        if observed_at not in cache:
            environment = self._telemetry.environment_at(
                plant_id, observed_at, self._env_tolerance
            )
            cache[observed_at] = (
                None if environment is None else environment.irradiance_w_m2
            )
        return cache[observed_at]
