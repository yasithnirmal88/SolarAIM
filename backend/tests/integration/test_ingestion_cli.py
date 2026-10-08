"""CLI for asset sync, one cycle, and resumable day backfill."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.__main__ import main
from app.core.config import get_settings
from app.models.application.ingestion import IngestionCycle
from app.scheduler import jobs
from app.sources.dto import SourceHealth
from app.sources.fake import FakeSourceClient

# Fake source time is 2026-09-28 08:00Z, which is 13:30 in Asia/Colombo.
# --days 3 is local 26, 27, and 28 Sep. Each window is that local day in UTC;
# the current day ends at the latest completed source window instead.
_SOURCE_TIME = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)
_STARTS = (
    datetime(2026, 9, 25, 18, 30, tzinfo=UTC),
    datetime(2026, 9, 26, 18, 30, tzinfo=UTC),
    datetime(2026, 9, 27, 18, 30, tzinfo=UTC),
)
_WINDOWS = (
    (_STARTS[0], _STARTS[1]),
    (_STARTS[1], _STARTS[2]),
    (_STARTS[2], _SOURCE_TIME),
)


class _LaterClock(FakeSourceClient):
    def health(self) -> SourceHealth:
        later = _SOURCE_TIME + timedelta(minutes=20)
        return SourceHealth(ok=True, source_time=later)


def test_three_day_backfill_creates_cycles_and_rerun_skips(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("SOURCE_ADAPTER", "fake")

    code = main(["backfill", "--days", "3"])
    captured = capsys.readouterr()
    assert code == 0, captured.err

    cycles = _cycles(committed_application_sessions)
    assert [
        (cycle.window_start, cycle.window_end, cycle.status, cycle.source_key)
        for cycle in cycles
    ] == [(start, end, "succeeded", "fake") for start, end in _WINDOWS]
    # Local 26 Sep is empty. Local 27 Sep has 5 readings. Local 28 Sep has
    # 12: the earlier 10 plus 2 SmartLogger plant rows.
    assert [cycle.readings_stored for cycle in cycles] == [0, 5, 12]
    first_ids = [cycle.id for cycle in cycles]

    code = main(["backfill", "--days", "3"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.count("skipped=true") == 3
    assert [cycle.id for cycle in _cycles(committed_application_sessions)] == first_ids


def test_backfill_retries_failed_and_partial_days(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("SOURCE_ADAPTER", "fake")
    with committed_application_sessions() as session:
        session.add(_existing(_WINDOWS[0], "failed"))
        session.add(_existing(_WINDOWS[1], "partial"))
        session.add(_existing(_WINDOWS[2], "succeeded"))
        session.commit()

    code = main(["backfill", "--days", "3"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.count("skipped=true") == 1

    grouped = _by_window(_cycles(committed_application_sessions))
    assert [cycle.status for cycle in grouped[_STARTS[0]]] == ["failed", "succeeded"]
    assert [cycle.status for cycle in grouped[_STARTS[1]]] == ["partial", "succeeded"]
    assert [cycle.status for cycle in grouped[_STARTS[2]]] == ["succeeded"]


def test_scheduler_continues_from_where_backfill_stopped(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("SOURCE_ADAPTER", "fake")
    assert main(["backfill", "--days", "1"]) == 0, capsys.readouterr().err

    monkeypatch.setattr(jobs, "get_source_client", lambda settings: _LaterClock())
    jobs.run_ingestion_tick(get_settings())

    cycles = _cycles(committed_application_sessions)
    assert [(cycle.window_start, cycle.window_end) for cycle in cycles] == [
        _WINDOWS[2],
        (_SOURCE_TIME, _SOURCE_TIME + timedelta(minutes=10)),
        (
            _SOURCE_TIME + timedelta(minutes=10),
            _SOURCE_TIME + timedelta(minutes=20),
        ),
    ]


def test_sync_assets_is_idempotent_and_run_cycle_uses_ten_minutes(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("SOURCE_ADAPTER", "fake")

    code = main(["sync-assets"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == "created=5 updated=0 unchanged=0"

    code = main(["sync-assets"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == "created=0 updated=0 unchanged=5"

    code = main(["run-cycle", "--window-start", "2026-09-28T07:30:00+00:00"])
    captured = capsys.readouterr()
    assert code == 0, captured.err

    cycles = _cycles(committed_application_sessions)
    assert len(cycles) == 1
    cycle = cycles[0]
    assert cycle.status == "succeeded"
    assert cycle.window_start == datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    assert cycle.window_end == datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    assert cycle.readings_stored == 12


def _existing(window: tuple[datetime, datetime], status: str) -> IngestionCycle:
    opened = datetime(2026, 9, 28, tzinfo=UTC)
    return IngestionCycle(
        source_key="fake",
        window_start=window[0],
        window_end=window[1],
        started_at=opened,
        finished_at=opened,
        status=status,
        readings_received=0,
        readings_stored=0,
        readings_rejected=0,
    )


def _cycles(factory: sessionmaker[Session]) -> list[IngestionCycle]:
    with factory() as session:
        return list(
            session.scalars(
                select(IngestionCycle).order_by(
                    IngestionCycle.window_start, IngestionCycle.started_at
                )
            ).all()
        )


def _by_window(
    cycles: list[IngestionCycle],
) -> dict[datetime, list[IngestionCycle]]:
    grouped: dict[datetime, list[IngestionCycle]] = {}
    for cycle in cycles:
        grouped.setdefault(cycle.window_start, []).append(cycle)
    return grouped
