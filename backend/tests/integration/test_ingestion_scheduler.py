import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.models.application.anomaly import AnomalyEvaluation
from app.models.application.assets import SolarString
from app.models.application.ingestion import IngestionCycle
from app.scheduler import jobs
from app.scheduler.jobs import run_ingestion_tick
from app.services.analysis.service import AnalysisService
from app.sources.base import SourceUnavailableError
from app.sources.dto import SourceBatch, SourceHealth
from app.sources.fake import FakeSourceClient

_SOURCE_TIME = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)
_LATEST_START = datetime(2026, 9, 28, 7, 50, tzinfo=UTC)
_READING_WINDOW = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)


def _settings() -> Settings:
    return get_settings().model_copy(
        update={"source_adapter": "fake", "cycle_interval_minutes": 10}
    )


def _cycles(factory: sessionmaker[Session]) -> list[IngestionCycle]:
    with factory() as session:
        return list(
            session.scalars(
                select(IngestionCycle).order_by(IngestionCycle.window_start)
            ).all()
        )


def test_one_tick_against_the_fake_adapter_creates_a_cycle(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    run_ingestion_tick(_settings())

    cycles = _cycles(committed_application_sessions)
    assert len(cycles) == 1
    cycle = cycles[0]
    assert cycle.source_key == "fake"
    assert cycle.status == "succeeded"
    assert cycle.window_start == _LATEST_START
    assert cycle.window_end == _SOURCE_TIME

    run_ingestion_tick(_settings())

    assert len(_cycles(committed_application_sessions)) == 1


def test_tick_catches_up_windows_since_the_latest_cycle(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    with committed_application_sessions() as session:
        session.add(
            IngestionCycle(
                source_key="fake",
                window_start=datetime(2026, 9, 28, 7, 30, tzinfo=UTC),
                window_end=datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
                started_at=datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
                finished_at=datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
                status="succeeded",
                readings_received=0,
                readings_stored=0,
                readings_rejected=0,
            )
        )
        session.commit()

    run_ingestion_tick(_settings())

    cycles = _cycles(committed_application_sessions)
    assert [cycle.window_start for cycle in cycles] == [
        datetime(2026, 9, 28, 7, 30, tzinfo=UTC),
        datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
        datetime(2026, 9, 28, 7, 50, tzinfo=UTC),
    ]
    assert all(cycle.status == "succeeded" for cycle in cycles)


class _Clock(FakeSourceClient):
    def __init__(self, source_time: datetime) -> None:
        super().__init__()
        self._source_time = source_time

    def health(self) -> SourceHealth:
        return SourceHealth(ok=True, source_time=self._source_time)


class _Unavailable(FakeSourceClient):
    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        raise SourceUnavailableError("mock source is unavailable")


def _use_source(monkeypatch: pytest.MonkeyPatch, source: FakeSourceClient) -> None:
    monkeypatch.setattr(jobs, "get_source_client", lambda settings: source)


def _evaluation_count(
    factory: sessionmaker[Session], cycle_id: uuid.UUID
) -> int:
    with factory() as session:
        return int(
            session.scalar(
                select(func.count())
                .select_from(AnomalyEvaluation)
                .where(AnomalyEvaluation.cycle_id == cycle_id)
            )
            or 0
        )


def _string_count(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        return int(
            session.scalar(select(func.count()).select_from(SolarString)) or 0
        )


def test_succeeded_cycle_is_evaluated(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_source(monkeypatch, _Clock(_READING_WINDOW + timedelta(minutes=10)))

    run_ingestion_tick(_settings())

    cycles = _cycles(committed_application_sessions)
    assert len(cycles) == 1
    cycle = cycles[0]
    assert cycle.status == "succeeded"
    assert cycle.window_start == _READING_WINDOW
    assert _string_count(committed_application_sessions) > 0
    assert _evaluation_count(
        committed_application_sessions, cycle.id
    ) == _string_count(committed_application_sessions)


def test_failed_cycle_skips_analysis(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[uuid.UUID] = []

    def record(self: AnalysisService, cycle_id: uuid.UUID) -> None:
        calls.append(cycle_id)

    monkeypatch.setattr(AnalysisService, "evaluate_cycle", record)
    _use_source(monkeypatch, _Unavailable())

    run_ingestion_tick(_settings())

    cycles = _cycles(committed_application_sessions)
    assert len(cycles) == 1
    assert cycles[0].status == "failed"
    assert calls == []
    assert _evaluation_count(committed_application_sessions, cycles[0].id) == 0


def test_analysis_exception_leaves_the_cycle_and_continues(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with committed_application_sessions() as session:
        session.add(
            IngestionCycle(
                source_key="fake",
                window_start=datetime(2026, 9, 28, 7, 20, tzinfo=UTC),
                window_end=_READING_WINDOW,
                started_at=_READING_WINDOW,
                finished_at=_READING_WINDOW,
                status="succeeded",
                readings_received=0,
                readings_stored=0,
                readings_rejected=0,
            )
        )
        session.commit()

    original = AnalysisService.evaluate_cycle
    calls = {"n": 0}

    def fail_once(self: AnalysisService, cycle_id: uuid.UUID):
        calls["n"] += 1
        if calls["n"] == 1:
            string_id = self._application.scalar(select(SolarString.id))
            assert string_id is not None
            self._application.add(
                AnomalyEvaluation(
                    string_id=string_id,
                    cycle_id=cycle_id,
                    outcome="ineligible",
                )
            )
            self._application.flush()
            raise RuntimeError("analysis broke")
        return original(self, cycle_id)

    monkeypatch.setattr(AnalysisService, "evaluate_cycle", fail_once)
    _use_source(
        monkeypatch,
        _Clock(datetime(2026, 9, 28, 7, 50, tzinfo=UTC)),
    )

    with caplog.at_level(logging.ERROR):
        run_ingestion_tick(_settings())

    cycles = _cycles(committed_application_sessions)
    by_start = {cycle.window_start: cycle for cycle in cycles}
    failed_analysis = by_start[_READING_WINDOW]
    next_window = by_start[datetime(2026, 9, 28, 7, 40, tzinfo=UTC)]
    assert failed_analysis.status == "succeeded"
    assert (
        failed_analysis.readings_received,
        failed_analysis.readings_stored,
        failed_analysis.readings_rejected,
    ) == (12, 12, 0)
    assert _evaluation_count(
        committed_application_sessions, failed_analysis.id
    ) == 0
    assert next_window.status == "succeeded"
    assert _evaluation_count(committed_application_sessions, next_window.id) > 0
    assert str(failed_analysis.id) in caplog.text
    assert "RuntimeError" in caplog.text
