import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.events import ConfirmedAlertEvent, EventDispatcher
from app.database.application import get_application_session_factory
from app.models.application.alert import Alert
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.baseline import BaselineProfile
from app.models.application.ingestion import IngestionCycle
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.services.alerts.service import AlertService
from app.services.analysis.service import AnalysisService
from tests.conftest import AssetFactory

# 05:30Z is 11:00 in Asia/Colombo, so every window below is local hour 11.
_T0 = datetime(2026, 9, 28, 5, 30, tzinfo=UTC)
_INTERVAL = timedelta(minutes=10)
_EXPECTED_A = 8.0


@dataclass
class _Dispatcher:
    events: list[ConfirmedAlertEvent] = field(default_factory=list)
    error: Exception | None = None

    def publish(self, event: ConfirmedAlertEvent) -> None:
        if self.error is not None:
            raise self.error
        self.events.append(event)


@dataclass
class _Alerts:
    calls: list[tuple[object, ...]] = field(default_factory=list)

    def refresh(
        self,
        string_id: uuid.UUID,
        fingerprint: str,
        seen_at: datetime,
        severity: str,
    ) -> None:
        self.calls.append(("refresh", string_id, fingerprint, seen_at, severity))

    def mark_recovered(
        self, string_id: uuid.UUID, fingerprint: str, at: datetime
    ) -> None:
        self.calls.append(("recovered", string_id, fingerprint, at))


@dataclass
class _Plant:
    plant: Plant
    inverter: Inverter
    strings: list[SolarString]
    unmonitored: SolarString


def _setup(application_session: Session, asset_factory: AssetFactory) -> _Plant:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    strings = [asset_factory.string(inverter) for _ in range(3)]
    unmonitored = asset_factory.string(inverter, monitored=False)
    for solar_string in strings:
        application_session.add(
            BaselineProfile(
                string_id=solar_string.id,
                irradiance_bucket=600,
                hour_of_day_local=11,
                month=9,
                version=1,
                expected_current_a=_EXPECTED_A,
                p10_current_a=7.0,
                p90_current_a=9.0,
                sample_count=40,
                built_from_start=_T0 - timedelta(days=30),
                built_from_end=_T0,
                built_at=_T0,
                effective=True,
            )
        )
    application_session.commit()
    return _Plant(plant, inverter, strings, unmonitored)


def _cycle(
    application_session: Session,
    index: int,
    *,
    status: str = "succeeded",
    length: timedelta = _INTERVAL,
) -> uuid.UUID:
    start = _T0 + index * _INTERVAL
    cycle = IngestionCycle(
        source_key="fake",
        window_start=start,
        window_end=start + length,
        started_at=start + length,
        status=status,
        readings_received=0,
        readings_stored=0,
        readings_rejected=0,
    )
    application_session.add(cycle)
    application_session.commit()
    return cycle.id


def _telemetry(
    telemetry_session: Session,
    fixture: _Plant,
    index: int,
    currents: dict[uuid.UUID, float],
    *,
    offsets: tuple[int, ...] = (0, 5),
    irradiance_w_m2: float = 650.0,
) -> None:
    """Readings at ``offsets`` minutes into window ``index``."""
    start = _T0 + index * _INTERVAL
    for offset in offsets:
        at = start + timedelta(minutes=offset)
        telemetry_session.add(
            EnvironmentReading(
                plant_id=fixture.plant.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="fake",
                irradiance_w_m2=irradiance_w_m2,
            )
        )
        telemetry_session.add(
            InverterReading(
                inverter_id=fixture.inverter.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="fake",
                status_text="Grid connected",
                status_norm="producing",
            )
        )
        for string_id, current in currents.items():
            telemetry_session.add(
                StringReading(
                    string_id=string_id,
                    observed_at=at,
                    ingestion_cycle_id=uuid.uuid4(),
                    source_key="fake",
                    source_record_id=f"{string_id}-{at.isoformat()}",
                    current_a=current,
                    voltage_v=600.0,
                    quality="ok",
                )
            )
    telemetry_session.flush()


def _currents(
    fixture: _Plant, first_a: float = _EXPECTED_A
) -> dict[uuid.UUID, float]:
    """Every string at the expected current, except the first at ``first_a``."""
    currents = {
        solar_string.id: _EXPECTED_A
        for solar_string in [*fixture.strings, fixture.unmonitored]
    }
    currents[fixture.strings[0].id] = first_a
    return currents


def _service(
    application_session: Session,
    telemetry_session: Session,
    dispatcher: _Dispatcher | EventDispatcher | None = None,
    alerts: _Alerts | AlertService | None = None,
    settings: Settings | None = None,
) -> AnalysisService:
    return AnalysisService(
        application_session,
        telemetry_session,
        Settings() if settings is None else settings,
        _Dispatcher() if dispatcher is None else dispatcher,
        _Alerts() if alerts is None else alerts,
    )


def _evaluations(
    session: Session, cycle_id: uuid.UUID
) -> dict[uuid.UUID, AnomalyEvaluation]:
    rows = session.scalars(
        select(AnomalyEvaluation).where(AnomalyEvaluation.cycle_id == cycle_id)
    )
    return {row.string_id: row for row in rows}


def _state(
    session: Session, string_id: uuid.UUID, fingerprint: str
) -> AnomalyConfirmationState | None:
    return session.scalar(
        select(AnomalyConfirmationState).where(
            AnomalyConfirmationState.string_id == string_id,
            AnomalyConfirmationState.fingerprint == fingerprint,
        )
    )


def test_every_string_gets_one_evaluation_with_baseline_level_and_confidence(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    cycle_id = _cycle(application_session, 0)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture))

    result = _service(application_session, telemetry_session).evaluate_cycle(
        cycle_id
    )

    assert result.status == "evaluated"
    assert (result.normal, result.abnormal, result.ineligible) == (3, 0, 1)
    evaluations = _evaluations(application_session, cycle_id)
    assert len(evaluations) == 4
    for solar_string in fixture.strings:
        evaluation = evaluations[solar_string.id]
        assert evaluation.outcome == "normal"
        assert evaluation.baseline_level == "string"
        assert evaluation.baseline_confidence == "high"
        assert evaluation.expected_current_a == _EXPECTED_A
        assert evaluation.deviation_ratio == 1.0
        assert evaluation.irradiance_w_m2 == 650.0
        assert evaluation.observed_at == _T0 + timedelta(minutes=5)
        assert evaluation.context_json is None
    unmonitored = evaluations[fixture.unmonitored.id]
    assert unmonitored.outcome == "ineligible"
    assert unmonitored.ineligibility_reason == "not_monitored"
    assert application_session.scalar(
        select(func.count()).select_from(AnomalyConfirmationState)
    ) == 0


def test_stale_and_no_reading_come_from_the_window_query(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    cycle_id = _cycle(application_session, 1)
    early = fixture.strings[1].id
    _telemetry(telemetry_session, fixture, 0, {early: _EXPECTED_A}, offsets=(5,))
    _telemetry(
        telemetry_session, fixture, 1, {fixture.strings[2].id: _EXPECTED_A}
    )

    _service(application_session, telemetry_session).evaluate_cycle(cycle_id)

    evaluations = _evaluations(application_session, cycle_id)
    assert evaluations[fixture.strings[0].id].ineligibility_reason == "stale"
    assert evaluations[early].ineligibility_reason == "no_reading"
    assert evaluations[fixture.strings[2].id].outcome == "normal"


def test_zero_current_uses_sibling_currents_from_the_same_cycle(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    cycle_id = _cycle(application_session, 0)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=0.0))

    result = _service(application_session, telemetry_session).evaluate_cycle(
        cycle_id
    )

    evaluation = _evaluations(application_session, cycle_id)[fixture.strings[0].id]
    assert evaluation.outcome == "abnormal"
    assert evaluation.fingerprint == "zero_current"
    assert evaluation.severity == "high"
    assert result.flags == 1


def test_second_call_on_the_same_cycle_writes_nothing(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    cycle_id = _cycle(application_session, 0)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))
    service = _service(application_session, telemetry_session)
    service.evaluate_cycle(cycle_id)

    again = service.evaluate_cycle(cycle_id)

    assert again.status == "skipped"
    assert again.skip_reason == "already_evaluated"
    assert len(_evaluations(application_session, cycle_id)) == 4
    state = _state(application_session, fixture.strings[0].id, "low_current")
    assert state is not None
    assert (state.state, state.consecutive_count) == ("potential", 1)


def test_older_or_repeated_window_does_not_move_confirmation(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    dispatcher = _Dispatcher()
    service = _service(application_session, telemetry_session, dispatcher)
    later = _cycle(application_session, 1)
    _telemetry(telemetry_session, fixture, 1, _currents(fixture, first_a=4.0))
    evaluated = service.evaluate_cycle(later)
    assert evaluated.status == "evaluated"
    flagged = _state(application_session, faulty, "low_current")
    assert flagged is not None
    assert (flagged.state, flagged.consecutive_count) == ("potential", 1)

    older = _cycle(application_session, 0)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture))
    skipped = service.evaluate_cycle(older)

    assert (skipped.status, skipped.skip_reason) == ("skipped", "window_out_of_order")
    assert _evaluations(application_session, older) == {}
    assert dispatcher.events == []
    held = _state(application_session, faulty, "low_current")
    assert held is not None
    assert (held.state, held.consecutive_count) == ("potential", 1)
    assert held.last_abnormal_cycle_id == later

    repeat_start = _T0 + _INTERVAL
    repeat = IngestionCycle(
        source_key="fake",
        window_start=repeat_start,
        window_end=repeat_start + _INTERVAL,
        started_at=repeat_start + _INTERVAL,
        status="succeeded",
        readings_received=0,
        readings_stored=0,
        readings_rejected=0,
    )
    application_session.add(repeat)
    application_session.commit()
    repeated = service.evaluate_cycle(repeat.id)

    assert (repeated.status, repeated.skip_reason) == (
        "skipped",
        "window_out_of_order",
    )
    assert _evaluations(application_session, repeat.id) == {}
    still = _state(application_session, faulty, "low_current")
    assert still is not None
    assert (still.state, still.consecutive_count) == ("potential", 1)
    assert still.last_abnormal_cycle_id == later


@pytest.mark.parametrize(
    ("status", "length", "reason"),
    [
        ("succeeded", timedelta(days=1), "not_a_cycle_window"),
        ("failed", _INTERVAL, "status_not_evaluable"),
        ("running", _INTERVAL, "status_not_evaluable"),
    ],
)
def test_day_long_and_failed_cycles_are_skipped(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    status: str,
    length: timedelta,
    reason: str,
) -> None:
    fixture = _setup(application_session, asset_factory)
    cycle_id = _cycle(application_session, 0, status=status, length=length)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))

    result = _service(application_session, telemetry_session).evaluate_cycle(
        cycle_id
    )

    assert (result.status, result.skip_reason) == ("skipped", reason)
    assert _evaluations(application_session, cycle_id) == {}


def test_unknown_cycle_raises(
    application_session: Session, telemetry_session: Session
) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        _service(application_session, telemetry_session).evaluate_cycle(
            uuid.uuid4()
        )


def test_two_consecutive_abnormal_cycles_publish_exactly_one_event(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    dispatcher = _Dispatcher()
    service = _service(application_session, telemetry_session, dispatcher)
    first_cycle = _cycle(application_session, 0)
    second_cycle = _cycle(application_session, 1)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))
    _telemetry(telemetry_session, fixture, 1, _currents(fixture, first_a=4.0))

    first = service.evaluate_cycle(first_cycle)
    assert (first.flags, first.confirmations, dispatcher.events) == (1, 0, [])
    flagged = _evaluations(application_session, first_cycle)[faulty]
    assert flagged.context_json == {
        "transitions": [
            {
                "fingerprint": "low_current",
                "from_state": "none",
                "to_state": "potential",
                "consecutive_count": 1,
            }
        ]
    }

    second = service.evaluate_cycle(second_cycle)

    assert (second.flags, second.confirmations) == (0, 1)
    assert dispatcher.events == [
        ConfirmedAlertEvent(
            string_id=faulty,
            fingerprint="low_current",
            severity="medium",
            cycle_id=second_cycle,
            first_detected_at=_T0 + timedelta(minutes=5),
            confirmed_at=_T0 + _INTERVAL + timedelta(minutes=5),
        )
    ]
    confirmed = _evaluations(application_session, second_cycle)[faulty]
    assert confirmed.context_json == {
        "transitions": [
            {
                "fingerprint": "low_current",
                "from_state": "potential",
                "to_state": "confirmed",
                "consecutive_count": 2,
            }
        ]
    }
    state = _state(application_session, faulty, "low_current")
    assert state is not None
    assert state.state == "confirmed"
    assert state.first_abnormal_cycle_id == first_cycle
    assert state.last_abnormal_cycle_id == second_cycle
    assert state.last_evaluated_cycle_id == second_cycle


@pytest.mark.parametrize("alerts_enabled", [False, True])
def test_alerts_enabled_gates_the_confirmed_alert(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    alerts_enabled: bool,
) -> None:
    """Two abnormal cycles still confirm. Only the enabled flag inserts an alert."""
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    recorded: list[ConfirmedAlertEvent] = []
    dispatcher = EventDispatcher()
    alert_service = AlertService(application_session)
    dispatcher.subscribe(ConfirmedAlertEvent, recorded.append)
    dispatcher.subscribe(ConfirmedAlertEvent, alert_service.on_confirmed)
    service = _service(
        application_session,
        telemetry_session,
        dispatcher,
        alert_service,
        Settings().model_copy(update={"alerts_enabled": alerts_enabled}),
    )
    first_cycle = _cycle(application_session, 0)
    second_cycle = _cycle(application_session, 1)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))
    _telemetry(telemetry_session, fixture, 1, _currents(fixture, first_a=4.0))

    first = service.evaluate_cycle(first_cycle)

    assert (first.flags, first.confirmations, recorded) == (1, 0, [])

    second = service.evaluate_cycle(second_cycle)

    assert (second.flags, second.confirmations) == (0, 1)
    assert _evaluations(application_session, first_cycle)[faulty].outcome == (
        "abnormal"
    )
    assert _evaluations(application_session, second_cycle)[faulty].outcome == (
        "abnormal"
    )
    state = _state(application_session, faulty, "low_current")
    assert state is not None
    assert (state.state, state.consecutive_count) == ("confirmed", 2)
    opened = list(
        application_session.scalars(
            select(Alert).where(Alert.string_id == faulty)
        )
    )
    if alerts_enabled:
        assert len(recorded) == 1
        assert len(opened) == 1
        assert opened[0].status == "open"
        return
    assert recorded == []
    assert opened == []


def test_refresh_and_recovery_go_to_the_alert_service(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    recorded: list[ConfirmedAlertEvent] = []
    dispatcher = EventDispatcher()
    alerts = AlertService(application_session)
    dispatcher.subscribe(ConfirmedAlertEvent, recorded.append)
    dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
    service = _service(application_session, telemetry_session, dispatcher, alerts)
    cycles = [_cycle(application_session, index) for index in range(4)]
    for index, current in enumerate((4.0, 4.0, 3.0, _EXPECTED_A)):
        _telemetry(telemetry_session, fixture, index, _currents(fixture, current))
    service.evaluate_cycle(cycles[0])
    service.evaluate_cycle(cycles[1])

    refreshed = service.evaluate_cycle(cycles[2])
    recovered = service.evaluate_cycle(cycles[3])

    assert len(recorded) == 1
    assert (refreshed.refreshes, recovered.recoveries) == (1, 1)
    alert = application_session.scalar(
        select(Alert).where(Alert.string_id == faulty)
    )
    assert alert is not None
    assert alert.status == "open"
    assert alert.severity == "high"
    assert alert.first_detected_at == _T0 + timedelta(minutes=5)
    assert alert.confirmed_at == _T0 + _INTERVAL + timedelta(minutes=5)
    assert alert.last_seen_at == _T0 + 2 * _INTERVAL + timedelta(minutes=5)
    assert alert.recovered_at == _T0 + 3 * _INTERVAL + timedelta(minutes=5)
    state = _state(application_session, faulty, "low_current")
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)


def test_normal_after_a_restarted_confirmation_recovers_the_open_alert(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    recorded: list[ConfirmedAlertEvent] = []
    dispatcher = EventDispatcher()
    alerts = AlertService(application_session)
    dispatcher.subscribe(ConfirmedAlertEvent, recorded.append)
    dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
    service = _service(application_session, telemetry_session, dispatcher, alerts)
    # Index 2 is a missed window, so the abnormal cycle at 3 is not consecutive.
    cycles = {
        index: _cycle(application_session, index) for index in (0, 1, 3, 4)
    }
    for index, current in ((0, 4.0), (1, 4.0), (3, 4.0), (4, _EXPECTED_A)):
        _telemetry(telemetry_session, fixture, index, _currents(fixture, current))
    service.evaluate_cycle(cycles[0])
    service.evaluate_cycle(cycles[1])

    restarted = service.evaluate_cycle(cycles[3])
    held = application_session.scalar(select(Alert).where(Alert.string_id == faulty))
    assert held is not None
    assert held.status == "open"
    assert held.recovered_at is None
    restarted_state = _state(application_session, faulty, "low_current")
    assert restarted_state is not None
    assert (restarted_state.state, restarted_state.consecutive_count) == (
        "potential",
        1,
    )

    recovered = service.evaluate_cycle(cycles[4])

    assert len(recorded) == 1
    assert (restarted.flags, restarted.recoveries, recovered.recoveries) == (1, 0, 1)
    alert = application_session.scalar(select(Alert).where(Alert.string_id == faulty))
    assert alert is not None
    assert alert.status == "open"
    assert alert.recovered_at == _T0 + 4 * _INTERVAL + timedelta(minutes=5)
    state = _state(application_session, faulty, "low_current")
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)


def test_normal_after_an_ineligible_reset_recovers_the_open_alert(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    recorded: list[ConfirmedAlertEvent] = []
    dispatcher = EventDispatcher()
    alerts = AlertService(application_session)
    dispatcher.subscribe(ConfirmedAlertEvent, recorded.append)
    dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
    service = _service(application_session, telemetry_session, dispatcher, alerts)
    # Index 2 is a missed window. Index 4 is night, so the restarted
    # confirmation clears without marking the alert recovered.
    cycles = {
        index: _cycle(application_session, index) for index in (0, 1, 3, 4, 5)
    }
    for index, current in ((0, 4.0), (1, 4.0), (3, 4.0), (5, _EXPECTED_A)):
        _telemetry(telemetry_session, fixture, index, _currents(fixture, current))
    _telemetry(
        telemetry_session,
        fixture,
        4,
        _currents(fixture),
        irradiance_w_m2=50.0,
    )
    service.evaluate_cycle(cycles[0])
    service.evaluate_cycle(cycles[1])
    service.evaluate_cycle(cycles[3])

    cleared = service.evaluate_cycle(cycles[4])
    held = application_session.scalar(select(Alert).where(Alert.string_id == faulty))
    assert held is not None
    assert held.status == "open"
    assert held.recovered_at is None
    assert cleared.recoveries == 0
    cleared_state = _state(application_session, faulty, "low_current")
    assert cleared_state is not None
    assert (cleared_state.state, cleared_state.consecutive_count) == ("none", 0)
    assert (
        _evaluations(application_session, cycles[4])[faulty].ineligibility_reason
        == "night"
    )

    recovered = service.evaluate_cycle(cycles[5])

    assert len(recorded) == 1
    assert recovered.recoveries == 1
    alert = application_session.scalar(select(Alert).where(Alert.string_id == faulty))
    assert alert is not None
    assert alert.status == "open"
    assert alert.recovered_at == _T0 + 5 * _INTERVAL + timedelta(minutes=5)


def test_flag_then_normal_does_not_recover(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    dispatcher = _Dispatcher()
    alerts = _Alerts()
    service = _service(application_session, telemetry_session, dispatcher, alerts)
    cycles = [_cycle(application_session, index) for index in range(2)]
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))
    _telemetry(telemetry_session, fixture, 1, _currents(fixture))

    flagged = service.evaluate_cycle(cycles[0])
    cleared = service.evaluate_cycle(cycles[1])

    assert (flagged.flags, cleared.recoveries) == (1, 0)
    assert dispatcher.events == []
    assert alerts.calls == []
    state = _state(application_session, fixture.strings[0].id, "low_current")
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)


def test_refresh_without_an_active_alert_publishes_a_new_event(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    dispatcher = _Dispatcher()
    alerts = _Alerts()
    service = _service(application_session, telemetry_session, dispatcher, alerts)
    cycles = [_cycle(application_session, index) for index in range(3)]
    for index in range(3):
        _telemetry(telemetry_session, fixture, index, _currents(fixture, first_a=4.0))

    for cycle_id in cycles:
        service.evaluate_cycle(cycle_id)

    assert [event.cycle_id for event in dispatcher.events] == cycles[1:]
    assert dispatcher.events[1].first_detected_at == _T0 + timedelta(minutes=5)
    assert alerts.calls == []


def test_error_mid_cycle_leaves_no_evaluation_and_no_state_change(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    faulty = fixture.strings[0].id
    dispatcher = _Dispatcher()
    service = _service(application_session, telemetry_session, dispatcher)
    first_cycle = _cycle(application_session, 0)
    second_cycle = _cycle(application_session, 1)
    _telemetry(telemetry_session, fixture, 0, _currents(fixture, first_a=4.0))
    _telemetry(telemetry_session, fixture, 1, _currents(fixture, first_a=4.0))
    service.evaluate_cycle(first_cycle)
    dispatcher.error = RuntimeError("handler failed")

    with pytest.raises(RuntimeError, match="handler failed"):
        service.evaluate_cycle(second_cycle)

    with get_application_session_factory()() as check:
        assert _evaluations(check, second_cycle) == {}
        state = _state(check, faulty, "low_current")
        assert state is not None
        assert (state.state, state.consecutive_count) == ("potential", 1)
        assert state.last_evaluated_cycle_id == first_cycle
