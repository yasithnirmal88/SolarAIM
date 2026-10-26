"""Run one ingestion cycle: fetch, validate, persist, close with status.

Each cycle uses one telemetry transaction and one application transaction.
``succeeded`` means no rejections and no conflicts. ``partial`` means some of
either. ``failed`` means the fetch failed or the telemetry transaction raised;
a failed cycle stores no readings. Unknown assets on mock and fake trigger
one asset sync and one retry per cycle. A northbound unknown stays rejected
until a mapping is confirmed. Plant rows on the batch are persisted with the rest.

``backfill`` persists each ``fetch_history`` day batch as its own cycle.
A day that already succeeded is skipped. Failed and partial days run again.
Asset ids resolve from ``asset_source_mappings`` first, then the source columns.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.ingestion import IngestionCycle
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    PlantReading,
    StringReading,
)
from app.repositories.assets import AssetRepository
from app.repositories.base import RepositoryError
from app.repositories.configuration import ConfigurationRepository
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.repositories.telemetry import InsertOutcome, TelemetryRepository
from app.services.assets.service import AssetSyncError, AssetSyncService
from app.services.ingestion.normalization import (
    INGESTION_CATEGORY,
    INVERTER_STATUS_MAP_KEY,
    inverter_status_map,
    normalize_inverter_reading,
)
from app.services.ingestion.validation import (
    RejectionReason,
    validate_string_readings,
)
from app.sources.base import (
    ExternalSourceClient,
    SourceContractError,
    SourceUnavailableError,
)
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    PlantReadingDTO,
    SourceBatch,
    StringReadingDTO,
)

logger = logging.getLogger(__name__)

_CONFLICT = "conflict"
_Asset = Plant | Inverter | SolarString


@dataclass(frozen=True)
class IngestionCycleResult:
    cycle_id: uuid.UUID
    status: str
    window_start: datetime
    window_end: datetime
    readings_received: int
    readings_stored: int
    readings_rejected: int
    error_summary: str | None


@dataclass(frozen=True)
class BackfillDay:
    window_start: datetime
    window_end: datetime
    skipped: bool
    result: IngestionCycleResult | None = None


@dataclass
class _Resolved:
    strings: list[tuple[uuid.UUID, StringReadingDTO]] = field(default_factory=list)
    inverters: list[tuple[uuid.UUID, InverterReadingDTO]] = field(
        default_factory=list
    )
    environment: list[tuple[uuid.UUID, EnvironmentReadingDTO]] = field(
        default_factory=list
    )
    plant: list[tuple[uuid.UUID, PlantReadingDTO]] = field(default_factory=list)
    rejections: Counter[str] = field(default_factory=Counter)


class IngestionService:
    def __init__(
        self,
        application_session: Session,
        telemetry_session: Session,
        source: ExternalSourceClient,
        settings: Settings,
    ) -> None:
        self._application = application_session
        self._telemetry_session = telemetry_session
        self._source = source
        self._settings = settings
        self._assets = AssetRepository(application_session)
        self._cycles = IngestionCycleRepository(application_session)
        self._configuration = ConfigurationRepository(application_session)
        self._telemetry = TelemetryRepository(telemetry_session)

    def run_cycle(self, window_start: datetime) -> IngestionCycleResult:
        window_start = _aware_utc(window_start, "window_start")
        window_end = window_start + timedelta(
            minutes=self._settings.cycle_interval_minutes
        )
        return self._run_window(window_start, window_end, None)

    def backfill(
        self, start: datetime, end: datetime
    ) -> Iterator[BackfillDay]:
        start = _aware_utc(start, "start")
        end = _aware_utc(end, "end")
        if end <= start:
            raise ValueError("end must be after start")
        for batch in self._source.fetch_history(start, end):
            window_start = _aware_utc(batch.window_start, "window_start")
            window_end = _aware_utc(batch.window_end, "window_end")
            if self._cycles.has_succeeded_window(
                self._source.source_key, window_start, window_end
            ):
                logger.info(
                    "backfill skip source_key=%s window_start=%s window_end=%s",
                    self._source.source_key,
                    window_start.isoformat(),
                    window_end.isoformat(),
                )
                yield BackfillDay(window_start, window_end, True, None)
                continue
            result = self._run_window(window_start, window_end, batch)
            logger.info(
                "backfill run source_key=%s window_start=%s "
                "window_end=%s status=%s",
                self._source.source_key,
                window_start.isoformat(),
                window_end.isoformat(),
                result.status,
            )
            yield BackfillDay(window_start, window_end, False, result)

    def _run_window(
        self,
        window_start: datetime,
        window_end: datetime,
        batch: SourceBatch | None,
    ) -> IngestionCycleResult:
        cycle = self._cycles.add(
            IngestionCycle(
                source_key=self._source.source_key,
                window_start=window_start,
                window_end=window_end,
                started_at=datetime.now(UTC),
                status="running",
                readings_received=0,
                readings_stored=0,
                readings_rejected=0,
            )
        )

        if batch is None:
            try:
                batch = self._source.fetch_readings(window_start, window_end)
            except (SourceUnavailableError, SourceContractError) as error:
                logger.warning(
                    "ingestion fetch failed cycle_id=%s error=%s",
                    cycle.id,
                    type(error).__name__,
                )
                return self._close(
                    cycle,
                    "failed",
                    0,
                    0,
                    Counter(),
                    f"fetch failed: {type(error).__name__}",
                )

        received = (
            len(batch.strings)
            + len(batch.inverters)
            + len(batch.environment)
            + len(batch.plant)
        )
        resolved = self._resolve(batch)
        if (
            self._source.source_key != "northbound"
            and resolved.rejections[RejectionReason.UNKNOWN_ASSET]
        ):
            self._sync_assets()
            resolved = self._resolve(batch)

        try:
            stored = self._persist(cycle.id, batch.source_key, resolved)
            self._telemetry_session.commit()
        except (RepositoryError, SQLAlchemyError) as error:
            self._telemetry_session.rollback()
            logger.error(
                "ingestion persistence failed cycle_id=%s error=%s",
                cycle.id,
                type(error).__name__,
            )
            return self._close(
                cycle,
                "failed",
                received,
                0,
                resolved.rejections,
                "telemetry persistence failed",
            )

        status = "partial" if resolved.rejections.total() else "succeeded"
        return self._close(cycle, status, received, stored, resolved.rejections)

    def _resolve(self, batch: SourceBatch) -> _Resolved:
        source_key = batch.source_key
        resolved = _Resolved()

        string_ids = self._ids(
            {row.source_asset_id for row in batch.strings},
            lambda source_id: self._assets.resolve_string(source_key, source_id),
        )
        validation = validate_string_readings(
            batch.strings,
            known_source_asset_ids=string_ids.keys(),
            source_time=batch.source_time,
            max_current_a=self._settings.max_string_current_a,
            max_voltage_v=self._settings.max_string_voltage_v,
        )
        resolved.strings = [
            (string_ids[row.source_asset_id], row) for row in validation.accepted
        ]
        resolved.rejections.update(str(row.reason) for row in validation.rejected)
        resolved.rejections[_CONFLICT] += len(validation.conflicts)

        inverter_ids = self._ids(
            {row.source_asset_id for row in batch.inverters},
            lambda source_id: self._assets.resolve_inverter(source_key, source_id),
        )
        for row in batch.inverters:
            inverter_id = inverter_ids.get(row.source_asset_id)
            if inverter_id is None:
                resolved.rejections[RejectionReason.UNKNOWN_ASSET] += 1
                continue
            resolved.inverters.append((inverter_id, row))

        plant_ids = self._ids(
            {row.plant_source_asset_id for row in batch.environment},
            lambda source_id: self._assets.resolve_plant(source_key, source_id),
        )
        for row in batch.environment:
            plant_id = plant_ids.get(row.plant_source_asset_id)
            if plant_id is None:
                resolved.rejections[RejectionReason.UNKNOWN_ASSET] += 1
                continue
            resolved.environment.append((plant_id, row))

        plant_reading_ids = self._ids(
            {row.source_asset_id for row in batch.plant},
            lambda source_id: self._assets.resolve_plant(source_key, source_id),
        )
        for row in batch.plant:
            plant_id = plant_reading_ids.get(row.source_asset_id)
            if plant_id is None:
                resolved.rejections[RejectionReason.UNKNOWN_ASSET] += 1
                continue
            resolved.plant.append((plant_id, row))

        return resolved

    @staticmethod
    def _ids(
        source_ids: set[str], lookup: Callable[[str], _Asset | None]
    ) -> dict[str, uuid.UUID]:
        found = {source_id: lookup(source_id) for source_id in source_ids}
        return {source_id: row.id for source_id, row in found.items() if row is not None}

    def _sync_assets(self) -> None:
        try:
            with self._application.begin_nested():
                AssetSyncService(self._application, self._source).sync(
                    self._source.source_key
                )
        except (SourceUnavailableError, SourceContractError, AssetSyncError) as error:
            logger.warning(
                "asset sync for unknown assets failed error=%s",
                type(error).__name__,
            )

    def _persist(
        self, cycle_id: uuid.UUID, source_key: str, resolved: _Resolved
    ) -> int:
        stored = 0
        for string_id, row in resolved.strings:
            outcome = self._telemetry.insert_string_reading(
                StringReading(
                    string_id=string_id,
                    observed_at=row.observed_at,
                    ingestion_cycle_id=cycle_id,
                    source_key=source_key,
                    source_record_id=row.source_record_id,
                    current_a=row.current_a,
                    voltage_v=row.voltage_v,
                    quality=row.quality,
                )
            )
            stored += self._count(
                outcome, cycle_id, row.source_asset_id, row.observed_at, resolved
            )

        status_map = self._status_map()
        for inverter_id, row in resolved.inverters:
            normalized = normalize_inverter_reading(row, status_map)
            outcome = self._telemetry.insert_inverter_reading(
                InverterReading(
                    inverter_id=inverter_id,
                    observed_at=row.observed_at,
                    ingestion_cycle_id=cycle_id,
                    source_key=source_key,
                    active_power_kw=normalized.active_power_kw,
                    status_text=normalized.status_text,
                    status_norm=normalized.status_norm,
                    daily_energy_kwh=normalized.daily_energy_kwh,
                    internal_temp_c=normalized.internal_temp_c,
                )
            )
            stored += self._count(
                outcome, cycle_id, row.source_asset_id, row.observed_at, resolved
            )

        for plant_id, row in resolved.environment:
            outcome = self._telemetry.insert_environment_reading(
                EnvironmentReading(
                    plant_id=plant_id,
                    observed_at=row.observed_at,
                    ingestion_cycle_id=cycle_id,
                    source_key=source_key,
                    irradiance_w_m2=row.irradiance_w_m2,
                    ambient_temp_c=row.ambient_temp_c,
                    module_temp_c=row.module_temp_c,
                    wind_speed_ms=row.wind_speed_ms,
                )
            )
            stored += self._count(
                outcome, cycle_id, row.plant_source_asset_id, row.observed_at, resolved
            )

        for plant_id, row in resolved.plant:
            outcome = self._telemetry.insert_plant_reading(
                PlantReading(
                    plant_id=plant_id,
                    observed_at=row.observed_at,
                    ingestion_cycle_id=cycle_id,
                    source_key=source_key,
                    active_power_kw=row.active_power_kw,
                    daily_yield_kwh=row.daily_yield_kwh,
                    total_yield_kwh=row.total_yield_kwh,
                )
            )
            stored += self._count(
                outcome, cycle_id, row.source_asset_id, row.observed_at, resolved
            )
        return stored

    @staticmethod
    def _count(
        outcome: InsertOutcome,
        cycle_id: uuid.UUID,
        source_asset_id: str,
        observed_at: datetime,
        resolved: _Resolved,
    ) -> int:
        if outcome == InsertOutcome.INSERTED:
            return 1
        if outcome == InsertOutcome.CONFLICT:
            resolved.rejections[_CONFLICT] += 1
            logger.warning(
                "reading conflict cycle_id=%s source_asset_id=%s observed_at=%s",
                cycle_id,
                source_asset_id,
                observed_at.isoformat(),
            )
        return 0

    def _status_map(self) -> Mapping[str, str]:
        row = self._configuration.get(INGESTION_CATEGORY, INVERTER_STATUS_MAP_KEY)
        return inverter_status_map(None if row is None else row.value_json)

    def _close(
        self,
        cycle: IngestionCycle,
        status: str,
        received: int,
        stored: int,
        rejections: Counter[str],
        reason: str | None = None,
    ) -> IngestionCycleResult:
        summary = _summary(reason, rejections)
        self._cycles.close(
            cycle.id,
            status=status,
            finished_at=datetime.now(UTC),
            readings_received=received,
            readings_stored=stored,
            readings_rejected=rejections.total(),
            error_summary=summary,
        )
        self._application.commit()
        return IngestionCycleResult(
            cycle_id=cycle.id,
            status=status,
            window_start=cycle.window_start,
            window_end=cycle.window_end,
            readings_received=received,
            readings_stored=stored,
            readings_rejected=rejections.total(),
            error_summary=summary,
        )


def _aware_utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(UTC)


def _summary(reason: str | None, rejections: Counter[str]) -> str | None:
    parts = [reason] if reason else []
    parts.extend(
        f"{name}={count}" for name, count in sorted(rejections.items()) if count
    )
    return "; ".join(parts) or None
