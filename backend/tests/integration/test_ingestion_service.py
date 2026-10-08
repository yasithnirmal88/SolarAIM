import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.catalog import PLANT_CODE, stable_id
from app.core.config import get_settings
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.ingestion import IngestionCycle
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    PlantReading,
    StringReading,
)
from app.repositories.base import RepositoryError
from app.repositories.telemetry import InsertOutcome, TelemetryRepository
from app.services.assets.service import AssetSyncService
from app.services.ingestion.service import IngestionCycleResult, IngestionService
from app.sources.base import SourceUnavailableError
from app.sources.dto import SourceAsset, SourceBatch, StringReadingDTO
from app.sources.fake import FakeSourceClient

_WINDOW_START = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
_PV1 = "BN2531044120:PV1"
# 6 string, 2 inverter, 2 environment, and 2 plant rows fall in the window.
_RECEIVED = 12


class _EditedSource(FakeSourceClient):
    """Fake source whose string rows pass through ``edit`` before returning."""

    def __init__(self, edit) -> None:
        super().__init__()
        self._edit = edit
        self.asset_fetches = 0

    def fetch_assets(self) -> list[SourceAsset]:
        self.asset_fetches += 1
        return super().fetch_assets()

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        batch = super().fetch_readings(window_start, window_end)
        return batch.model_copy(update={"strings": self._edit(batch.strings)})


class _UnavailableSource(FakeSourceClient):
    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        raise SourceUnavailableError("mock source is unavailable")


def _pv1_current(current_a: float):
    def edit(rows: list[StringReadingDTO]) -> list[StringReadingDTO]:
        return [
            row.model_copy(update={"current_a": current_a})
            if row.source_asset_id == _PV1
            and row.observed_at == _WINDOW_START
            else row
            for row in rows
        ]

    return edit


@pytest.fixture
def sessions(
    committed_application_sessions: sessionmaker[Session],
) -> Iterator[tuple[Session, Session]]:
    application = committed_application_sessions()
    telemetry = get_telemetry_session_factory()()
    try:
        yield application, telemetry
    finally:
        application.close()
        telemetry.close()


def _synced(sessions: tuple[Session, Session]) -> None:
    application, _ = sessions
    AssetSyncService(application, FakeSourceClient()).sync("fake")
    application.commit()


def _run(
    sessions: tuple[Session, Session], source: FakeSourceClient
) -> IngestionCycleResult:
    application, telemetry = sessions
    return IngestionService(
        application, telemetry, source, get_settings()
    ).run_cycle(_WINDOW_START)


def _stored_cycle(session: Session, result: IngestionCycleResult) -> IngestionCycle:
    session.expire_all()
    cycle = session.get(IngestionCycle, result.cycle_id)
    assert cycle is not None
    return cycle


def _telemetry_rows(session: Session) -> int:
    session.expire_all()
    return sum(
        int(session.scalar(select(func.count()).select_from(model)) or 0)
        for model in (StringReading, InverterReading, EnvironmentReading, PlantReading)
    )


def test_clean_window_succeeds_and_replay_is_already_present(
    sessions: tuple[Session, Session],
) -> None:
    _synced(sessions)
    application, telemetry = sessions

    result = _run(sessions, FakeSourceClient())

    assert result.status == "succeeded"
    assert result.window_end == datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    assert (result.readings_received, result.readings_stored) == (_RECEIVED, _RECEIVED)
    assert result.readings_rejected == 0
    assert result.error_summary is None
    cycle = _stored_cycle(application, result)
    assert cycle.status == "succeeded"
    assert cycle.source_key == "fake"
    assert cycle.finished_at is not None
    assert cycle.readings_stored == _RECEIVED
    assert _telemetry_rows(telemetry) == _RECEIVED
    inverters = telemetry.scalars(select(InverterReading)).all()
    assert {row.status_norm for row in inverters} == {"producing"}
    assert {row.ingestion_cycle_id for row in inverters} == {result.cycle_id}

    replay = _run(sessions, FakeSourceClient())

    assert replay.status == "succeeded"
    assert (replay.readings_stored, replay.readings_rejected) == (0, 0)
    assert _telemetry_rows(telemetry) == _RECEIVED


def test_rejected_row_makes_the_cycle_partial(
    sessions: tuple[Session, Session],
) -> None:
    _synced(sessions)
    application, telemetry = sessions

    result = _run(sessions, _EditedSource(_pv1_current(99.0)))

    assert result.status == "partial"
    assert result.readings_received == _RECEIVED
    assert (result.readings_stored, result.readings_rejected) == (_RECEIVED - 1, 1)
    assert result.error_summary == "out_of_range=1"
    assert "99" not in result.error_summary
    assert _stored_cycle(application, result).status == "partial"
    assert _telemetry_rows(telemetry) == _RECEIVED - 1


def test_fetch_error_fails_the_cycle_with_zero_readings(
    sessions: tuple[Session, Session],
) -> None:
    _synced(sessions)
    application, telemetry = sessions

    result = _run(sessions, _UnavailableSource())

    assert result.status == "failed"
    assert (
        result.readings_received,
        result.readings_stored,
        result.readings_rejected,
    ) == (0, 0, 0)
    assert result.error_summary == "fetch failed: SourceUnavailableError"
    cycle = _stored_cycle(application, result)
    assert cycle.status == "failed"
    assert cycle.finished_at is not None
    assert _telemetry_rows(telemetry) == 0


def test_persistence_exception_rolls_back_and_fails_the_cycle(
    sessions: tuple[Session, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _synced(sessions)
    application, telemetry = sessions

    def broken(self: TelemetryRepository, reading: EnvironmentReading) -> None:
        raise RepositoryError("telemetry store rejected the write")

    monkeypatch.setattr(TelemetryRepository, "insert_environment_reading", broken)

    result = _run(sessions, FakeSourceClient())

    assert result.status == "failed"
    assert result.readings_received == _RECEIVED
    assert result.readings_stored == 0
    assert result.error_summary == "telemetry persistence failed"
    assert _stored_cycle(application, result).status == "failed"
    assert _telemetry_rows(telemetry) == 0


def test_changed_values_for_a_stored_reading_are_a_conflict(
    sessions: tuple[Session, Session],
) -> None:
    _synced(sessions)
    application, telemetry = sessions
    assert _run(sessions, FakeSourceClient()).status == "succeeded"

    result = _run(sessions, _EditedSource(_pv1_current(1.5)))

    assert result.status == "partial"
    assert (result.readings_stored, result.readings_rejected) == (0, 1)
    assert result.error_summary == "conflict=1"
    assert _stored_cycle(application, result).readings_rejected == 1
    assert _telemetry_rows(telemetry) == _RECEIVED
    pv1 = telemetry.scalars(
        select(StringReading).where(StringReading.observed_at == _WINDOW_START)
    ).all()
    assert 1.5 not in {row.current_a for row in pv1}


def test_unknown_assets_trigger_exactly_one_sync_and_one_retry(
    sessions: tuple[Session, Session],
) -> None:
    application, telemetry = sessions

    def add_unknown(rows: list[StringReadingDTO]) -> list[StringReadingDTO]:
        stray = rows[0].model_copy(update={"source_asset_id": "BN0000000000:PV1"})
        return [*rows, stray]

    source = _EditedSource(add_unknown)

    result = _run(sessions, source)

    assert source.asset_fetches == 1
    assert result.status == "partial"
    assert result.readings_received == _RECEIVED + 1
    assert (result.readings_stored, result.readings_rejected) == (_RECEIVED, 1)
    assert result.error_summary == "unknown_asset=1"
    assert _stored_cycle(application, result).status == "partial"
    assert _telemetry_rows(telemetry) == _RECEIVED


def test_fake_batch_stores_plant_reading_and_replay_is_already_present(
    sessions: tuple[Session, Session],
) -> None:
    _synced(sessions)
    _, telemetry = sessions

    result = _run(sessions, FakeSourceClient())

    stored = list(
        telemetry.scalars(
            select(PlantReading).order_by(PlantReading.observed_at)
        ).all()
    )
    assert [
        (
            row.observed_at,
            row.active_power_kw,
            row.daily_yield_kwh,
            row.total_yield_kwh,
        )
        for row in stored
    ] == [
        (_WINDOW_START, 83.9, 197.3, 51234.6),
        (datetime(2026, 9, 28, 7, 35, tzinfo=UTC), 84.5, 204.3, 51241.6),
    ]
    assert stored[0].plant_id == stable_id(PLANT_CODE)
    assert stored[0].source_key == "fake"
    assert {row.ingestion_cycle_id for row in stored} == {result.cycle_id}

    first = stored[0]
    replay = PlantReading(
        plant_id=first.plant_id,
        observed_at=first.observed_at,
        ingestion_cycle_id=uuid.uuid4(),
        source_key=first.source_key,
        active_power_kw=first.active_power_kw,
        daily_yield_kwh=first.daily_yield_kwh,
        total_yield_kwh=first.total_yield_kwh,
    )
    assert (
        TelemetryRepository(telemetry).insert_plant_reading(replay)
        == InsertOutcome.ALREADY_PRESENT
    )
    telemetry.expire_all()
    assert telemetry.scalar(select(func.count()).select_from(PlantReading)) == 2
