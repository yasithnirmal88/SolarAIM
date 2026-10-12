"""APScheduler process. Ingestion interval plus one nightly baseline job per plant."""

import uuid
from dataclasses import dataclass

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import Settings
from app.database.application import get_application_session_factory
from app.repositories.assets import AssetRepository
from app.scheduler.jobs import run_baseline_rebuild, run_ingestion_tick

INGESTION_JOB_ID = "ingestion"


@dataclass(frozen=True)
class _PlantSchedule:
    plant_id: uuid.UUID
    timezone: str


def start_scheduler(settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_ingestion_tick,
        IntervalTrigger(
            minutes=settings.cycle_interval_minutes,
            timezone="UTC",
        ),
        id=INGESTION_JOB_ID,
        coalesce=True,
        max_instances=1,
        kwargs={"settings": settings},
        replace_existing=True,
    )
    for plant in _plant_schedules():
        scheduler.add_job(
            run_baseline_rebuild,
            CronTrigger(
                hour=settings.baseline_rebuild_hour_local,
                minute=0,
                timezone=plant.timezone,
            ),
            id=f"baseline-rebuild:{plant.plant_id}",
            coalesce=True,
            max_instances=1,
            kwargs={"settings": settings, "plant_id": plant.plant_id},
            replace_existing=True,
        )
    scheduler.start()
    return scheduler


def _plant_schedules() -> list[_PlantSchedule]:
    session = get_application_session_factory()()
    try:
        plants = AssetRepository(session).list_plants()
        return [_PlantSchedule(plant.id, plant.timezone) for plant in plants]
    finally:
        session.close()
