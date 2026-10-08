from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.models.application.ingestion import IngestionCycle
from app.scheduler.jobs import run_ingestion_tick

_SOURCE_TIME = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)
_LATEST_START = datetime(2026, 9, 28, 7, 50, tzinfo=UTC)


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
