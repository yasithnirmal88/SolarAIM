"""Nightly baseline rebuild is one cron job per plant."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.scheduler.jobs import run_baseline_rebuild
from app.scheduler.runner import INGESTION_JOB_ID, reschedule, start_scheduler
from tests.conftest import AssetFactory


def test_baseline_job_uses_the_plant_timezone_and_configured_hour(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    with committed_application_sessions() as session:
        plant = AssetFactory(session).plant(timezone="Asia/Colombo")
        session.commit()
        plant_id = plant.id

    settings = get_settings().model_copy(
        update={"baseline_rebuild_hour_local": 3, "source_adapter": "fake"}
    )
    scheduler = start_scheduler(settings)
    try:
        job = scheduler.get_job(f"baseline-rebuild:{plant_id}")
        assert job is not None
        assert job.func is run_baseline_rebuild
        assert job.coalesce is True
        assert job.max_instances == 1
        assert job.kwargs["plant_id"] == plant_id
        assert isinstance(job.trigger, CronTrigger)
        assert job.trigger.timezone == ZoneInfo("Asia/Colombo")
        rendered = str(job.trigger)
        assert "hour='3'" in rendered
        assert "minute='0'" in rendered
        assert scheduler.get_job(INGESTION_JOB_ID) is not None
    finally:
        scheduler.shutdown(wait=False)


def test_reschedule_applies_new_interval_and_hour(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    with committed_application_sessions() as session:
        plant = AssetFactory(session).plant(timezone="Asia/Colombo")
        session.commit()
        plant_id = plant.id

    settings = get_settings().model_copy(
        update={
            "baseline_rebuild_hour_local": 3,
            "cycle_interval_minutes": 10,
            "source_adapter": "fake",
        }
    )
    scheduler = start_scheduler(settings)
    try:
        settings.baseline_rebuild_hour_local = 5
        settings.cycle_interval_minutes = 5
        reschedule(scheduler, settings)

        ingestion = scheduler.get_job(INGESTION_JOB_ID)
        assert ingestion is not None
        assert ingestion.trigger.interval == timedelta(minutes=5)
        baseline = scheduler.get_job(f"baseline-rebuild:{plant_id}")
        assert baseline is not None
        assert baseline.kwargs["plant_id"] == plant_id
        assert baseline.trigger.timezone == ZoneInfo("Asia/Colombo")
        assert "hour='5'" in str(baseline.trigger)
    finally:
        scheduler.shutdown(wait=False)
