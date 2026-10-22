import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.application.ingestion import IngestionCycle
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    PlantReading,
    StringReading,
)
from app.repositories.base import RepositoryError
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.repositories.telemetry import InsertOutcome, TelemetryRepository

_START = datetime(2026, 9, 28, 2, 0, tzinfo=UTC)


def _cycle() -> IngestionCycle:
    window_start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    return IngestionCycle(
        source_key="mock",
        window_start=window_start,
        window_end=window_start + timedelta(minutes=10),
        started_at=window_start,
        status="running",
        readings_received=0,
        readings_stored=0,
        readings_rejected=0,
    )


def _string_reading(
    *,
    string_id: uuid.UUID | None = None,
    observed_at: datetime | None = None,
    current_a: float = 4.5,
    voltage_v: float | None = 40.0,
    quality: str = "ok",
    source_record_id: str | None = "rec-1",
    ingestion_cycle_id: uuid.UUID | None = None,
    reading_id: uuid.UUID | None = None,
) -> StringReading:
    reading = StringReading(
        string_id=string_id or uuid.uuid4(),
        observed_at=observed_at or _START,
        ingestion_cycle_id=ingestion_cycle_id or uuid.uuid4(),
        source_key="mock",
        source_record_id=source_record_id,
        current_a=current_a,
        voltage_v=voltage_v,
        quality=quality,
    )
    if reading_id is not None:
        reading.reading_id = reading_id
    return reading


def _replay(reading: StringReading, *, current_a: float | None = None) -> StringReading:
    return _string_reading(
        string_id=reading.string_id,
        observed_at=reading.observed_at,
        current_a=reading.current_a if current_a is None else current_a,
        voltage_v=reading.voltage_v,
        quality=reading.quality,
        source_record_id=reading.source_record_id,
        ingestion_cycle_id=uuid.uuid4(),
        reading_id=uuid.uuid4(),
    )


def _string_count(session: Session, string_id: uuid.UUID) -> int:
    return session.scalar(
        select(func.count())
        .select_from(StringReading)
        .where(StringReading.string_id == string_id)
    )


def test_cycle_opens_running_and_closes_with_counts(
    application_session: Session,
) -> None:
    repo = IngestionCycleRepository(application_session)
    opened = repo.add(_cycle())

    assert opened.status == "running"
    assert opened.finished_at is None
    assert opened.readings_received == 0
    assert repo.get(opened.id) is opened

    finished_at = opened.window_end
    closed = repo.close(
        opened.id,
        status="succeeded",
        finished_at=finished_at,
        readings_received=4,
        readings_stored=3,
        readings_rejected=1,
    )

    assert closed.id == opened.id
    assert closed.status == "succeeded"
    assert closed.finished_at == finished_at
    assert closed.readings_received == 4
    assert closed.readings_stored == 3
    assert closed.readings_rejected == 1
    assert closed.error_summary is None

    failed = repo.add(_cycle())
    repo.close(
        failed.id,
        status="failed",
        finished_at=failed.window_end,
        readings_received=0,
        readings_stored=0,
        readings_rejected=0,
        error_summary="source unavailable",
    )
    loaded = repo.get(failed.id)
    assert loaded is not None
    assert loaded.status == "failed"
    assert loaded.error_summary == "source unavailable"

    partial = repo.add(_cycle())
    repo.close(
        partial.id,
        status="partial",
        finished_at=partial.window_end,
        readings_received=2,
        readings_stored=1,
        readings_rejected=1,
        error_summary="1 conflict",
    )
    assert repo.get(partial.id).status == "partial"


def test_close_missing_cycle_is_rejected(application_session: Session) -> None:
    repo = IngestionCycleRepository(application_session)

    with pytest.raises(RepositoryError, match="ingestion cycle does not exist"):
        repo.close(
            uuid.uuid4(),
            status="succeeded",
            finished_at=datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
            readings_received=0,
            readings_stored=0,
            readings_rejected=0,
        )

    assert repo.get(uuid.uuid4()) is None


def test_string_replay_same_values_is_already_present(
    telemetry_session: Session,
) -> None:
    repo = TelemetryRepository(telemetry_session)
    original = _string_reading()
    original_cycle = original.ingestion_cycle_id

    assert repo.insert_string_reading(original) == InsertOutcome.INSERTED

    replay = _replay(original)
    assert repo.insert_string_reading(replay) == InsertOutcome.ALREADY_PRESENT
    assert _string_count(telemetry_session, original.string_id) == 1

    stored = repo.string_readings_in_range(
        original.string_id,
        _START,
        _START + timedelta(minutes=5),
    )
    assert len(stored) == 1
    assert stored[0].reading_id == original.reading_id
    assert stored[0].ingestion_cycle_id == original_cycle
    assert stored[0].current_a == 4.5


def test_string_different_values_are_conflict(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    original = _string_reading(current_a=4.5)

    assert repo.insert_string_reading(original) == InsertOutcome.INSERTED
    assert repo.insert_string_reading(_replay(original, current_a=1.5)) == (
        InsertOutcome.CONFLICT
    )
    assert _string_count(telemetry_session, original.string_id) == 1

    stored = repo.string_readings_in_range(
        original.string_id,
        _START,
        _START + timedelta(minutes=5),
    )
    assert stored[0].current_a == 4.5
    assert stored[0].reading_id == original.reading_id


def test_same_source_record_for_another_string_is_conflict(
    telemetry_session: Session,
) -> None:
    repo = TelemetryRepository(telemetry_session)
    original = _string_reading(source_record_id="rec-shared")
    other = _string_reading(
        source_record_id="rec-shared",
        current_a=4.5,
        voltage_v=40.0,
        quality="ok",
    )

    assert repo.insert_string_reading(original) == InsertOutcome.INSERTED
    assert repo.insert_string_reading(other) == InsertOutcome.CONFLICT
    assert _string_count(telemetry_session, original.string_id) == 1
    assert _string_count(telemetry_session, other.string_id) == 0


def test_inverter_replay_and_conflict(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    inverter_id = uuid.uuid4()
    cycle_id = uuid.uuid4()
    reading = InverterReading(
        inverter_id=inverter_id,
        observed_at=_START,
        ingestion_cycle_id=cycle_id,
        source_key="mock",
        active_power_kw=12.5,
        status_text="Grid connected",
        status_norm="producing",
        daily_energy_kwh=80.0,
        internal_temp_c=41.0,
    )

    assert repo.insert_inverter_reading(reading) == InsertOutcome.INSERTED
    replay = InverterReading(
        inverter_id=inverter_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        active_power_kw=12.5,
        status_text="Grid connected",
        status_norm="producing",
        daily_energy_kwh=80.0,
        internal_temp_c=41.0,
    )
    assert repo.insert_inverter_reading(replay) == InsertOutcome.ALREADY_PRESENT

    changed = InverterReading(
        inverter_id=inverter_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        active_power_kw=1.0,
        status_text="Grid connected",
        status_norm="producing",
        daily_energy_kwh=80.0,
        internal_temp_c=41.0,
    )
    assert repo.insert_inverter_reading(changed) == InsertOutcome.CONFLICT

    stored = repo.inverter_readings_in_range(
        inverter_id, _START, _START + timedelta(minutes=5)
    )
    assert len(stored) == 1
    assert stored[0].active_power_kw == 12.5
    assert stored[0].ingestion_cycle_id == cycle_id


def test_environment_replay_and_conflict(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    plant_id = uuid.uuid4()
    cycle_id = uuid.uuid4()
    reading = EnvironmentReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=cycle_id,
        source_key="mock",
        irradiance_w_m2=640.0,
        ambient_temp_c=30.0,
        module_temp_c=36.5,
        wind_speed_ms=2.0,
    )

    assert repo.insert_environment_reading(reading) == InsertOutcome.INSERTED
    replay = EnvironmentReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        irradiance_w_m2=640.0,
        ambient_temp_c=30.0,
        module_temp_c=36.5,
        wind_speed_ms=2.0,
    )
    assert repo.insert_environment_reading(replay) == InsertOutcome.ALREADY_PRESENT
    changed = EnvironmentReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        irradiance_w_m2=100.0,
        ambient_temp_c=30.0,
        module_temp_c=36.5,
        wind_speed_ms=2.0,
    )
    assert repo.insert_environment_reading(changed) == InsertOutcome.CONFLICT

    stored = repo.environment_readings_in_range(
        plant_id, _START, _START + timedelta(minutes=5)
    )
    assert len(stored) == 1
    assert stored[0].irradiance_w_m2 == 640.0
    assert stored[0].ingestion_cycle_id == cycle_id


def test_plant_replay_and_conflict(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    plant_id = uuid.uuid4()
    cycle_id = uuid.uuid4()
    reading = PlantReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=cycle_id,
        source_key="mock",
        active_power_kw=83.9,
        daily_yield_kwh=197.3,
        total_yield_kwh=51234.6,
    )

    assert repo.insert_plant_reading(reading) == InsertOutcome.INSERTED
    replay = PlantReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        active_power_kw=83.9,
        daily_yield_kwh=197.3,
        total_yield_kwh=51234.6,
    )
    assert repo.insert_plant_reading(replay) == InsertOutcome.ALREADY_PRESENT
    changed = PlantReading(
        plant_id=plant_id,
        observed_at=_START,
        ingestion_cycle_id=uuid.uuid4(),
        source_key="mock",
        active_power_kw=1.0,
        daily_yield_kwh=197.3,
        total_yield_kwh=51234.6,
    )
    assert repo.insert_plant_reading(changed) == InsertOutcome.CONFLICT

    stored = list(
        telemetry_session.scalars(
            select(PlantReading).where(PlantReading.plant_id == plant_id)
        ).all()
    )
    assert len(stored) == 1
    assert stored[0].active_power_kw == 83.9
    assert stored[0].ingestion_cycle_id == cycle_id


def test_latest_plant_reading_is_the_newest_row(
    telemetry_session: Session,
) -> None:
    repo = TelemetryRepository(telemetry_session)
    plant_id = uuid.uuid4()
    other_id = uuid.uuid4()
    later = _START + timedelta(minutes=10)
    repo.insert_plant_reading(
        PlantReading(
            plant_id=plant_id,
            observed_at=_START,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=10.0,
            daily_yield_kwh=1.0,
            total_yield_kwh=100.0,
        )
    )
    repo.insert_plant_reading(
        PlantReading(
            plant_id=plant_id,
            observed_at=later,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=22.5,
            daily_yield_kwh=2.0,
            total_yield_kwh=122.5,
        )
    )
    repo.insert_plant_reading(
        PlantReading(
            plant_id=other_id,
            observed_at=later + timedelta(minutes=10),
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=99.0,
            daily_yield_kwh=9.0,
            total_yield_kwh=999.0,
        )
    )

    latest = repo.latest_plant_reading(plant_id)

    assert latest is not None
    assert latest.observed_at == later
    assert latest.active_power_kw == 22.5
    assert repo.latest_plant_reading(uuid.uuid4()) is None


def test_window_starts_include_window_end(application_session: Session) -> None:
    repo = IngestionCycleRepository(application_session)
    first_start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    second_start = first_start + timedelta(minutes=10)
    first = repo.add(
        IngestionCycle(
            source_key="mock",
            window_start=first_start,
            window_end=first_start + timedelta(minutes=10),
            started_at=first_start,
            status="succeeded",
        )
    )
    second = repo.add(
        IngestionCycle(
            source_key="mock",
            window_start=second_start,
            window_end=second_start + timedelta(minutes=10),
            started_at=second_start,
            status="succeeded",
        )
    )

    windows = repo.window_starts([first.id, second.id, uuid.uuid4()])

    assert repo.window_starts([]) == {}
    assert set(windows) == {first.id, second.id}
    assert windows[first.id].window_start == first.window_start
    assert windows[first.id].window_end == first.window_end
    assert windows[second.id].window_end == second.window_end


def test_latest_per_string(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    first_string = uuid.uuid4()
    second_string = uuid.uuid4()
    missing = uuid.uuid4()
    early = _START
    later = _START + timedelta(minutes=10)

    repo.insert_string_reading(
        _string_reading(
            string_id=first_string,
            observed_at=early,
            current_a=1.0,
            source_record_id="a-early",
        )
    )
    repo.insert_string_reading(
        _string_reading(
            string_id=first_string,
            observed_at=later,
            current_a=3.0,
            source_record_id="a-later",
        )
    )
    repo.insert_string_reading(
        _string_reading(
            string_id=second_string,
            observed_at=early,
            current_a=2.0,
            source_record_id="b-early",
        )
    )

    latest = {
        row.string_id: row
        for row in repo.latest_per_string([first_string, second_string, missing])
    }
    assert set(latest) == {first_string, second_string}
    assert latest[first_string].current_a == 3.0
    assert latest[first_string].observed_at == later
    assert latest[second_string].current_a == 2.0

    inside_early_window = {
        row.string_id: row
        for row in repo.latest_per_string(
            [first_string, second_string],
            start=early,
            end=later,
        )
    }
    assert inside_early_window[first_string].current_a == 1.0
    assert inside_early_window[second_string].current_a == 2.0
    assert repo.latest_per_string([]) == []


def test_range_queries_are_half_open(telemetry_session: Session) -> None:
    repo = TelemetryRepository(telemetry_session)
    string_id = uuid.uuid4()
    other_string = uuid.uuid4()
    inverter_id = uuid.uuid4()
    plant_id = uuid.uuid4()
    early = _START
    middle = _START + timedelta(minutes=5)
    later = _START + timedelta(minutes=10)

    repo.insert_string_reading(
        _string_reading(
            string_id=string_id,
            observed_at=early,
            current_a=1.0,
            source_record_id="s-early",
        )
    )
    repo.insert_string_reading(
        _string_reading(
            string_id=string_id,
            observed_at=middle,
            current_a=2.0,
            source_record_id="s-middle",
        )
    )
    repo.insert_string_reading(
        _string_reading(
            string_id=string_id,
            observed_at=later,
            current_a=3.0,
            source_record_id="s-later",
        )
    )
    repo.insert_string_reading(
        _string_reading(
            string_id=other_string,
            observed_at=middle,
            current_a=9.0,
            source_record_id="other",
        )
    )

    ranged = repo.string_readings_in_range(string_id, early, later)
    assert [row.current_a for row in ranged] == [1.0, 2.0]
    assert repo.string_readings_in_range(string_id, middle, later)[0].current_a == 2.0

    repo.insert_inverter_reading(
        InverterReading(
            inverter_id=inverter_id,
            observed_at=early,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=10.0,
            status_text=None,
            status_norm=None,
            daily_energy_kwh=None,
            internal_temp_c=None,
        )
    )
    repo.insert_inverter_reading(
        InverterReading(
            inverter_id=inverter_id,
            observed_at=later,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=11.0,
            status_text=None,
            status_norm=None,
            daily_energy_kwh=None,
            internal_temp_c=None,
        )
    )
    inverter_rows = repo.inverter_readings_in_range(inverter_id, early, later)
    assert [row.active_power_kw for row in inverter_rows] == [10.0]

    repo.insert_environment_reading(
        EnvironmentReading(
            plant_id=plant_id,
            observed_at=early,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            irradiance_w_m2=100.0,
            ambient_temp_c=None,
            module_temp_c=None,
            wind_speed_ms=None,
        )
    )
    repo.insert_environment_reading(
        EnvironmentReading(
            plant_id=plant_id,
            observed_at=later,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            irradiance_w_m2=200.0,
            ambient_temp_c=None,
            module_temp_c=None,
            wind_speed_ms=None,
        )
    )
    environment_rows = repo.environment_readings_in_range(plant_id, early, later)
    assert [row.irradiance_w_m2 for row in environment_rows] == [100.0]


def _environment(
    plant_id: uuid.UUID,
    observed_at: datetime,
    irradiance_w_m2: float,
    *,
    source_key: str = "mock",
) -> EnvironmentReading:
    return EnvironmentReading(
        plant_id=plant_id,
        observed_at=observed_at,
        ingestion_cycle_id=uuid.uuid4(),
        source_key=source_key,
        irradiance_w_m2=irradiance_w_m2,
        ambient_temp_c=None,
        module_temp_c=None,
        wind_speed_ms=None,
    )


def test_environment_at_picks_nearest_within_tolerance(
    telemetry_session: Session,
) -> None:
    repo = TelemetryRepository(telemetry_session)
    plant_id = uuid.uuid4()
    other_plant_id = uuid.uuid4()
    target = _START
    tolerance = timedelta(minutes=10)

    earlier = _environment(plant_id, target - timedelta(minutes=8), 100.0)
    nearer = _environment(plant_id, target + timedelta(minutes=3), 200.0)
    outside = _environment(plant_id, target + timedelta(minutes=12), 900.0)
    other_plant = _environment(other_plant_id, target, 1.0)
    edge = _environment(plant_id, target + timedelta(hours=2), 300.0)
    tie_earlier = _environment(plant_id, target + timedelta(minutes=20), 400.0)
    tie_later = _environment(plant_id, target + timedelta(minutes=28), 500.0)
    for reading in (
        earlier,
        nearer,
        outside,
        other_plant,
        edge,
        tie_earlier,
        tie_later,
    ):
        assert repo.insert_environment_reading(reading) == InsertOutcome.INSERTED

    match = repo.environment_at(plant_id, target, tolerance)
    assert match is not None
    assert match.plant_id == plant_id
    assert match.observed_at == nearer.observed_at
    assert match.irradiance_w_m2 == 200.0

    from_the_earlier_side = repo.environment_at(
        plant_id,
        target - timedelta(minutes=7),
        tolerance,
    )
    assert from_the_earlier_side is not None
    assert from_the_earlier_side.observed_at == earlier.observed_at

    assert repo.environment_at(plant_id, target, timedelta(minutes=2)) is None

    on_the_edge = repo.environment_at(
        plant_id,
        edge.observed_at + tolerance,
        tolerance,
    )
    assert on_the_edge is not None
    assert on_the_edge.observed_at == edge.observed_at
    assert (
        repo.environment_at(
            plant_id,
            edge.observed_at + tolerance + timedelta(seconds=1),
            tolerance,
        )
        is None
    )

    tie = repo.environment_at(plant_id, target + timedelta(minutes=24), tolerance)
    assert tie is not None
    assert tie.observed_at == tie_earlier.observed_at
