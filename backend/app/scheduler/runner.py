"""APScheduler process.

Ingestion interval, notification retry, the hourly digest, shelf expiry, and
one nightly baseline job per plant.
"""

import uuid
from dataclasses import dataclass
from datetime import tzinfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import Settings
from app.database.application import get_application_session_factory
from app.repositories.assets import AssetRepository
from app.scheduler.jobs import (
    run_baseline_rebuild,
    run_ingestion_tick,
    run_notification_digest,
    run_notification_retry,
    run_shelf_expiry,
)
from app.services.notifications.config import RETRY_INTERVAL_MINUTES

INGESTION_JOB_ID = "ingestion"
NOTIFICATION_RETRY_JOB_ID = "notification-retry"
NOTIFICATION_DIGEST_JOB_ID = "notification-digest"
SHELF_EXPIRY_JOB_ID = "alert-shelf-expiry"
SHELF_EXPIRY_INTERVAL_MINUTES = 1
_BASELINE_JOB_PREFIX = "baseline-rebuild:"


@dataclass(frozen=True)
class _PlantSchedule:
    plant_id: uuid.UUID
    timezone: str


def start_scheduler(settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_ingestion_tick,
        _ingestion_trigger(settings),
        id=INGESTION_JOB_ID,
        coalesce=True,
        max_instances=1,
        kwargs={"settings": settings},
        replace_existing=True,
    )
    scheduler.add_job(
        run_notification_retry,
        IntervalTrigger(minutes=RETRY_INTERVAL_MINUTES, timezone="UTC"),
        id=NOTIFICATION_RETRY_JOB_ID,
        coalesce=True,
        max_instances=1,
        kwargs={"settings": settings},
        replace_existing=True,
    )
    scheduler.add_job(
        run_notification_digest,
        CronTrigger(minute=1, timezone="UTC"),
        id=NOTIFICATION_DIGEST_JOB_ID,
        coalesce=True,
        max_instances=1,
        kwargs={"settings": settings},
        replace_existing=True,
    )
    scheduler.add_job(
        run_shelf_expiry,
        IntervalTrigger(minutes=SHELF_EXPIRY_INTERVAL_MINUTES, timezone="UTC"),
        id=SHELF_EXPIRY_JOB_ID,
        coalesce=True,
        max_instances=1,
        replace_existing=True,
    )
    for plant in _plant_schedules():
        scheduler.add_job(
            run_baseline_rebuild,
            _baseline_trigger(settings, plant.timezone),
            id=f"{_BASELINE_JOB_PREFIX}{plant.plant_id}",
            coalesce=True,
            max_instances=1,
            kwargs={"settings": settings, "plant_id": plant.plant_id},
            replace_existing=True,
        )
    scheduler.start()
    return scheduler


def reschedule(scheduler: BaseScheduler, settings: Settings) -> None:
    """Rebuild job triggers from ``settings``. Job ids and kwargs are kept."""
    scheduler.reschedule_job(INGESTION_JOB_ID, trigger=_ingestion_trigger(settings))
    for job in scheduler.get_jobs():
        if job.id.startswith(_BASELINE_JOB_PREFIX):
            scheduler.reschedule_job(
                job.id, trigger=_baseline_trigger(settings, job.trigger.timezone)
            )


def _ingestion_trigger(settings: Settings) -> IntervalTrigger:
    return IntervalTrigger(minutes=settings.cycle_interval_minutes, timezone="UTC")


def _baseline_trigger(settings: Settings, timezone: str | tzinfo) -> CronTrigger:
    return CronTrigger(
        hour=settings.baseline_rebuild_hour_local, minute=0, timezone=timezone
    )


def _plant_schedules() -> list[_PlantSchedule]:
    session = get_application_session_factory()()
    try:
        plants = AssetRepository(session).list_plants()
        return [_PlantSchedule(plant.id, plant.timezone) for plant in plants]
    finally:
        session.close()
