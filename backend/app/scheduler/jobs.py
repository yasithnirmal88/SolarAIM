"""Scheduler jobs.

Ingestion wakes on the wall clock and chooses windows from source time.
The baseline rebuild runs at the plant's local hour; its data window comes
from stored readings, not the clock.
"""

import logging
import uuid
from datetime import datetime

from app.core.config import Settings
from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.scheduler.windows import due_window_starts
from app.services.baseline.builder import BaselineBuilder
from app.services.ingestion.service import IngestionService
from app.sources.base import (
    ExternalSourceClient,
    SourceContractError,
    SourceUnavailableError,
)
from app.sources.registry import get_source_client

logger = logging.getLogger(__name__)


def run_ingestion_tick(settings: Settings) -> None:
    source = get_source_client(settings)
    source_time = _source_time(source)
    if source_time is None:
        return

    application_factory = get_application_session_factory()
    telemetry_factory = get_telemetry_session_factory()
    with application_factory() as application, telemetry_factory() as telemetry:
        latest = IngestionCycleRepository(application).latest_for_source(
            source.source_key
        )
        latest_end = None if latest is None else latest.window_end
        try:
            starts = due_window_starts(
                source_time,
                settings.cycle_interval_minutes,
                latest_end,
            )
        except ValueError:
            logger.warning(
                "ingestion tick skipped: source time is not timezone-aware"
            )
            return
        if not starts:
            return
        logger.info(
            "ingestion tick source_key=%s windows=%s",
            source.source_key,
            len(starts),
        )
        service = IngestionService(application, telemetry, source, settings)
        for window_start in starts:
            service.run_cycle(window_start)


def _source_time(source: ExternalSourceClient) -> datetime | None:
    try:
        health = source.health()
    except (SourceUnavailableError, SourceContractError) as error:
        logger.warning("ingestion tick skipped error=%s", type(error).__name__)
        return None
    if not health.ok or health.source_time is None:
        logger.warning("ingestion tick skipped: source time unavailable")
        return None
    return health.source_time


def run_baseline_rebuild(settings: Settings, plant_id: uuid.UUID) -> None:
    """Rebuild one plant's baseline from stored telemetry."""
    application_factory = get_application_session_factory()
    telemetry_factory = get_telemetry_session_factory()
    with application_factory() as application, telemetry_factory() as telemetry:
        report = BaselineBuilder(application, telemetry, settings).rebuild(plant_id)
    logger.info(
        "baseline rebuild plant_id=%s version=%s samples_used=%s cells_written=%s",
        plant_id,
        report.version,
        report.samples_used,
        report.cells_written,
    )
