"""Synchronous operator actions: cycle, baselines, asset sync, source health."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ValidationError
from app.models.application.assets import AssetSourceMapping
from app.repositories.assets import AssetRepository
from app.scheduler.jobs import IngestionWindowResult, run_ingestion_window
from app.services.analysis.service import CycleEvaluationResult
from app.services.assets.mapping import AssetMappingListing, AssetMappingService
from app.services.assets.service import AssetSyncResult, AssetSyncService
from app.services.baseline.builder import BaselineBuildReport, BaselineBuilder
from app.sources.base import ExternalSourceClient
from app.sources.registry import get_source_client, is_shared_source_client


@dataclass(frozen=True)
class CycleRun:
    cycle_id: uuid.UUID
    status: str
    window_start: datetime
    window_end: datetime
    readings_received: int
    readings_stored: int
    readings_rejected: int
    error_summary: str | None
    evaluation: CycleEvaluationResult | None


@dataclass(frozen=True)
class SourceHealthReport:
    ok: bool
    source_time: datetime | None


class OperationsService:
    def __init__(
        self,
        application: Session,
        telemetry: Session,
        settings: Settings,
    ) -> None:
        self._application = application
        self._telemetry = telemetry
        self._settings = settings

    def run_cycle(self, window_start: datetime) -> CycleRun:
        source = get_source_client(self._settings)
        try:
            result = run_ingestion_window(
                self._application,
                self._telemetry,
                source,
                self._settings,
                window_start,
            )
        except Exception:
            self._application.rollback()
            self._telemetry.rollback()
            raise
        finally:
            _close_source(source)
        return _cycle_run(result)

    def rebuild_baselines(
        self, window_days: int | None
    ) -> list[BaselineBuildReport]:
        if window_days is not None and window_days < 1:
            raise ValidationError("window_days must be at least 1")
        plants = [
            plant
            for plant in AssetRepository(self._application).list_plants()
            if plant.active
        ]
        builder = BaselineBuilder(
            self._application, self._telemetry, self._settings
        )
        return [builder.rebuild(plant.id, window_days) for plant in plants]

    def sync_assets(self) -> AssetSyncResult:
        if self._settings.source_adapter == "northbound":
            raise ValidationError(
                "northbound assets are confirmed through asset mappings"
            )
        source = get_source_client(self._settings)
        try:
            result = AssetSyncService(self._application, source).sync(
                source.source_key
            )
            self._application.commit()
        except Exception:
            self._application.rollback()
            raise
        finally:
            _close_source(source)
        return result

    def source_health(self) -> SourceHealthReport:
        source = get_source_client(self._settings)
        try:
            health = source.health()
        finally:
            _close_source(source)
        return SourceHealthReport(ok=health.ok, source_time=health.source_time)

    def list_asset_mappings(self) -> AssetMappingListing:
        source = get_source_client(self._settings)
        try:
            return AssetMappingService(self._application).list_for_source(source)
        finally:
            _close_source(source)

    def confirm_asset_mapping(
        self,
        asset_type: str,
        asset_id: uuid.UUID,
        source_key: str,
        source_asset_id: str,
    ) -> AssetSourceMapping:
        try:
            mapping = AssetMappingService(self._application).confirm(
                asset_type,
                asset_id,
                source_key,
                source_asset_id,
            )
            self._application.commit()
        except Exception:
            self._application.rollback()
            raise
        return mapping


def _cycle_run(result: IngestionWindowResult) -> CycleRun:
    return CycleRun(
        cycle_id=result.cycle_id,
        status=result.status,
        window_start=result.window_start,
        window_end=result.window_end,
        readings_received=result.readings_received,
        readings_stored=result.readings_stored,
        readings_rejected=result.readings_rejected,
        error_summary=result.error_summary,
        evaluation=result.evaluation,
    )


def _close_source(source: ExternalSourceClient) -> None:
    # The registry keeps one Northbound client for the process. Closing it
    # here drops the session the scheduler still uses.
    if is_shared_source_client(source):
        return
    close = getattr(source, "close", None)
    if close is not None:
        close()
