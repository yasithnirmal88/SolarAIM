"""APScheduler process for the ingestion cycle. No detection jobs."""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import Settings
from app.scheduler.jobs import run_ingestion_tick

INGESTION_JOB_ID = "ingestion"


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
    scheduler.start()
    return scheduler
