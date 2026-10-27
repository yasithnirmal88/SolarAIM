import asyncio
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest

from app.main import create_app
from app.scheduler.jobs import (
    run_ingestion_tick,
    run_notification_digest,
    run_notification_retry,
    run_shelf_expiry,
)
from app.scheduler.runner import (
    INGESTION_JOB_ID,
    NOTIFICATION_DIGEST_JOB_ID,
    NOTIFICATION_RETRY_JOB_ID,
    SHELF_EXPIRY_JOB_ID,
)
from app.scheduler.windows import due_window_starts, floor_to_interval
from tests.unit.test_config import _settings

_COLOMBO = timezone(timedelta(hours=5, minutes=30))


def test_floor_uses_source_time_in_utc() -> None:
    source_time = datetime(2026, 9, 28, 13, 7, tzinfo=_COLOMBO)

    assert floor_to_interval(source_time, 10) == datetime(
        2026, 9, 28, 7, 30, tzinfo=UTC
    )


def test_first_tick_runs_only_the_latest_completed_window() -> None:
    source_time = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)

    assert due_window_starts(source_time, 10, None) == [
        datetime(2026, 9, 28, 7, 50, tzinfo=UTC)
    ]


def test_catch_up_runs_every_window_since_the_latest_cycle() -> None:
    source_time = datetime(2026, 9, 28, 8, 7, tzinfo=UTC)
    latest_end = datetime(2026, 9, 28, 7, 0, tzinfo=UTC)

    starts = due_window_starts(source_time, 10, latest_end)

    assert starts[0] == latest_end
    assert starts[-1] == datetime(2026, 9, 28, 7, 50, tzinfo=UTC)
    assert len(starts) == 6


def test_caught_up_source_has_no_due_window() -> None:
    boundary = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)

    assert due_window_starts(boundary, 10, boundary) == []


def test_ingestion_job_is_registered_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No plants, so the nightly job is not registered. Plant jobs are covered
    # by the integration test, and this unit test must not open a database.
    monkeypatch.setattr("app.scheduler.runner._plant_schedules", lambda: [])
    settings = _settings(
        scheduler_enabled=True,
        source_adapter="fake",
        cycle_interval_minutes=10,
    )
    app = create_app(
        application_store_check=lambda: True,
        telemetry_store_check=lambda: True,
        settings=settings,
    )

    async def request() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
            ) as client:
                response = await client.get("/health/live")
                assert response.status_code == 200
                job = app.state.scheduler.get_job(INGESTION_JOB_ID)
                assert job is not None
                assert job.func is run_ingestion_tick
                assert job.coalesce is True
                assert job.max_instances == 1
                assert job.trigger.interval == timedelta(minutes=10)
                retry = app.state.scheduler.get_job(NOTIFICATION_RETRY_JOB_ID)
                assert retry is not None
                assert retry.func is run_notification_retry
                assert retry.coalesce is True
                assert retry.max_instances == 1
                assert retry.trigger.interval == timedelta(minutes=5)
                digest = app.state.scheduler.get_job(NOTIFICATION_DIGEST_JOB_ID)
                assert digest is not None
                assert digest.func is run_notification_digest
                assert digest.coalesce is True
                assert digest.max_instances == 1
                assert "minute='1'" in str(digest.trigger)
                shelf = app.state.scheduler.get_job(SHELF_EXPIRY_JOB_ID)
                assert shelf is not None
                assert shelf.func is run_shelf_expiry
                assert shelf.trigger.interval == timedelta(minutes=1)
                assert len(app.state.scheduler.get_jobs()) == 4

    asyncio.run(request())
    assert app.state.scheduler.running is False


def test_scheduler_stays_off_unless_enabled() -> None:
    app = create_app(
        application_store_check=lambda: True,
        telemetry_store_check=lambda: True,
        settings=_settings(scheduler_enabled=False),
    )

    async def request() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
            ) as client:
                response = await client.get("/health/live")
                assert response.status_code == 200
                assert app.state.scheduler is None

    asyncio.run(request())
