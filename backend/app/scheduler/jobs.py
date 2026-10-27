"""Scheduler jobs.

Ingestion wakes on the wall clock and chooses windows from source time.
The baseline rebuild runs at the plant's local hour; its data window comes
from stored readings, not the clock.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.events import ConfirmedAlertEvent, EventDispatcher
from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.scheduler.windows import due_window_starts
from app.services.alerts.service import AlertService
from app.services.analysis.service import AnalysisService, CycleEvaluationResult
from app.services.notifications.channel import NotificationChannel
from app.services.notifications.service import NotificationService
from app.services.baseline.builder import BaselineBuilder
from app.services.ingestion.service import IngestionCycleResult, IngestionService
from app.sources.base import (
    ExternalSourceClient,
    SourceContractError,
    SourceUnavailableError,
)
from app.sources.registry import get_source_client

logger = logging.getLogger(__name__)

_EVALUABLE_CYCLE_STATUSES = frozenset({"succeeded", "partial"})


@dataclass(frozen=True)
class IngestionWindowResult:
    """One ingested window plus the evaluation when analysis ran."""

    cycle_id: uuid.UUID
    status: str
    window_start: datetime
    window_end: datetime
    readings_received: int
    readings_stored: int
    readings_rejected: int
    error_summary: str | None
    evaluation: CycleEvaluationResult | None = None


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
        for window_start in starts:
            run_ingestion_window(
                application, telemetry, source, settings, window_start
            )


def run_ingestion_window(
    application: Session,
    telemetry: Session,
    source: ExternalSourceClient,
    settings: Settings,
    window_start: datetime,
) -> IngestionWindowResult:
    """Ingest one window, then evaluate a succeeded or partial cycle.

    An analysis error is logged and rolled back. The ingestion cycle row
    stays as ingestion closed it, and the caller can run the next window.
    A failed ingestion is returned with ``evaluation`` left empty.
    """
    result = IngestionService(
        application, telemetry, source, settings
    ).run_cycle(window_start)
    if result.status not in _EVALUABLE_CYCLE_STATUSES:
        return _window_result(result, None)
    dispatcher = EventDispatcher()
    alerts = AlertService(application)
    dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
    # Phase 9: delivery is subscribed beside the alert handler.
    dispatcher.subscribe(
        ConfirmedAlertEvent,
        NotificationService(application, settings).on_confirmed,
    )
    evaluation: CycleEvaluationResult | None = None
    try:
        evaluation = AnalysisService(
            application, telemetry, settings, dispatcher, alerts
        ).evaluate_cycle(result.cycle_id)
    except Exception as error:
        logger.error(
            "analysis failed cycle_id=%s error=%s",
            result.cycle_id,
            type(error).__name__,
        )
        application.rollback()
        evaluation = None
    return _window_result(result, evaluation)


def _window_result(
    result: IngestionCycleResult,
    evaluation: CycleEvaluationResult | None,
) -> IngestionWindowResult:
    return IngestionWindowResult(
        cycle_id=result.cycle_id,
        status=result.status,
        window_start=result.window_start,
        window_end=result.window_end,
        readings_received=result.readings_received,
        readings_stored=result.readings_stored,
        readings_rejected=result.readings_rejected,
        error_summary=result.error_summary,
        evaluation=evaluation,
    )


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


def run_notification_retry(
    settings: Settings,
    channel: NotificationChannel | None = None,
) -> None:
    """Retry each pending notification once. The caller owns the schedule."""
    factory = get_application_session_factory()
    session = factory()
    try:
        NotificationService(session, settings, channel).retry_pending()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def run_notification_digest(
    settings: Settings,
    channel: NotificationChannel | None = None,
) -> None:
    """Send the previous hour's digest when the digest mode is on."""
    factory = get_application_session_factory()
    session = factory()
    try:
        written = NotificationService(session, settings, channel).send_digest()
        if written:
            logger.info("notification digest rows=%s", written)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def run_shelf_expiry() -> None:
    """Unshelve alerts whose shelf ran out, with an audit row each."""
    factory = get_application_session_factory()
    session = factory()
    try:
        expired = AlertService(session).expire_shelves()
        if expired:
            logger.info("alert shelves expired count=%s", expired)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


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
