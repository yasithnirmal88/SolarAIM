"""Five-cycle acceptance sequences for the two-cycle alert rule.

Each scenario ingests consecutive 10-minute windows from the fake adapter,
then evaluates the cycle. Readings are scripted into a per-test fixture
directory. Strings share one inverter, with daylight environment rows,
producing inverter rows, and prebuilt baseline cells.
"""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.events import ConfirmedAlertEvent, EventDispatcher
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.alert import Alert
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.assets import SolarString
from app.models.application.baseline import BaselineProfile
from app.services.alerts.service import AlertService
from app.services.analysis.fingerprints import LOW_CURRENT
from app.services.analysis.service import AnalysisService, CycleEvaluationResult
from app.services.assets.service import AssetSyncService
from app.services.ingestion.service import IngestionService
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    SourceAsset,
    StringReadingDTO,
)
from app.sources.fake import FakeSourceClient

_CYCLES = 5
_INTERVAL = timedelta(minutes=10)
# 05:30Z is 11:00 in Asia/Colombo, so every window is local hour 11 in September.
_START = datetime(2026, 9, 28, 5, 30, tzinfo=UTC)
_EXPECTED_A = 8.0
# 4.5 / 8.0 = 0.5625: below the 0.60 low-current ratio, above 0.50 and zero current.
_CLOUD_CURRENT_A = 4.5
# Half of expected. Ratio 0.50 is low_current at medium severity.
_FAULT_CURRENT_A = 4.0
_DAYLIGHT = 650.0
_NIGHT = 150.0
_PLANT = "vallibel-dolahena-plant-1"
_INVERTER = "BN2531044120"
_SUBJECT = "BN2531044120:PV1"
_SIBLING = "BN2531044120:PV2"
_MISSING: dict[str, float] | None = None

_Before = Callable[[Session], None]


def _at(index: int) -> datetime:
    return _START + index * _INTERVAL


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


def _healthy(subject_a: float = _EXPECTED_A) -> dict[str, float]:
    return {_SUBJECT: subject_a, _SIBLING: _EXPECTED_A}


def _write_source(
    directory: Path,
    cycles: list[dict[str, float] | None],
    irradiance: float,
) -> None:
    """One fixture directory: assets plus a reading at each window start."""
    directory.mkdir(parents=True, exist_ok=True)
    assets = [
        SourceAsset(
            kind="plant",
            source_key="fake",
            source_asset_id=_PLANT,
            parent_source_asset_id=None,
            code=_PLANT,
            name="Vallibel Dolahena - Plant 1",
            extra={"timezone": "Asia/Colombo"},
        ),
        SourceAsset(
            kind="inverter",
            source_key="fake",
            source_asset_id=_INVERTER,
            parent_source_asset_id=_PLANT,
            code="mdb1-inverter-01",
            name="MDB1 - Inverter-01",
            extra={"logger_code": "mdb1"},
        ),
        SourceAsset(
            kind="string",
            source_key="fake",
            source_asset_id=_SUBJECT,
            parent_source_asset_id=_INVERTER,
            code="mdb1-inverter-01-pv01",
            name="PV1",
            monitored_hint=True,
        ),
        SourceAsset(
            kind="string",
            source_key="fake",
            source_asset_id=_SIBLING,
            parent_source_asset_id=_INVERTER,
            code="mdb1-inverter-01-pv02",
            name="PV2",
            monitored_hint=True,
        ),
    ]
    strings: list[StringReadingDTO] = []
    inverters: list[InverterReadingDTO] = []
    environment: list[EnvironmentReadingDTO] = []
    for index, currents in enumerate(cycles):
        at = _at(index)
        inverters.append(
            InverterReadingDTO(
                source_asset_id=_INVERTER,
                observed_at=at,
                active_power_kw=40.0,
                status_text="Grid connected",
                daily_energy_kwh=None,
                internal_temp_c=None,
            )
        )
        environment.append(
            EnvironmentReadingDTO(
                plant_source_asset_id=_PLANT,
                observed_at=at,
                irradiance_w_m2=irradiance,
                ambient_temp_c=None,
                module_temp_c=None,
                wind_speed_ms=None,
            )
        )
        if currents is None:
            continue
        for source_id, current_a in currents.items():
            strings.append(
                StringReadingDTO(
                    source_asset_id=source_id,
                    observed_at=at,
                    current_a=current_a,
                    voltage_v=610.0,
                )
            )
    readings = {
        "source_time": _at(_CYCLES).isoformat(),
        "strings": [row.model_dump(mode="json") for row in strings],
        "inverters": [row.model_dump(mode="json") for row in inverters],
        "environment": [row.model_dump(mode="json") for row in environment],
        "plant": [],
    }
    (directory / "assets.json").write_bytes(
        TypeAdapter(list[SourceAsset]).dump_json(assets)
    )
    (directory / "readings.json").write_text(
        json.dumps(readings), encoding="utf-8"
    )


def _prepare(application: Session, source: FakeSourceClient) -> None:
    AssetSyncService(application, source).sync("fake")
    strings = application.scalars(select(SolarString)).all()
    for solar_string in strings:
        application.add(
            BaselineProfile(
                string_id=solar_string.id,
                irradiance_bucket=600,
                hour_of_day_local=11,
                month=9,
                version=1,
                expected_current_a=_EXPECTED_A,
                p10_current_a=7.0,
                p90_current_a=9.0,
                sample_count=36,
                built_from_start=_START - timedelta(days=30),
                built_from_end=_START,
                built_at=_START,
                effective=True,
            )
        )
    application.commit()


class _Step:
    def __init__(
        self,
        cycle_id: uuid.UUID,
        result: CycleEvaluationResult,
        alert_count: int,
    ) -> None:
        self.cycle_id = cycle_id
        self.result = result
        self.alert_count = alert_count


class _Run:
    def __init__(
        self,
        application: Session,
        subject_id: uuid.UUID,
        sibling_id: uuid.UUID,
        steps: list[_Step],
    ) -> None:
        self.application = application
        self.subject_id = subject_id
        self.sibling_id = sibling_id
        self.steps = steps


def _scenario(
    tmp_path: Path,
    sessions: tuple[Session, Session],
    cycles: list[dict[str, float] | None],
    *,
    irradiance: float = _DAYLIGHT,
    before: dict[int, _Before] | None = None,
) -> _Run:
    application, telemetry = sessions
    _write_source(tmp_path / "source", cycles, irradiance)
    source = FakeSourceClient(tmp_path / "source")
    _prepare(application, source)
    settings = get_settings()
    steps: list[_Step] = []
    for index in range(_CYCLES):
        if before is not None and index in before:
            before[index](application)
        ingested = IngestionService(
            application, telemetry, source, settings
        ).run_cycle(_at(index))
        assert ingested.status == "succeeded", ingested.error_summary
        dispatcher = EventDispatcher()
        alerts = AlertService(application)
        dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
        result = AnalysisService(
            application, telemetry, settings, dispatcher, alerts
        ).evaluate_cycle(ingested.cycle_id)
        assert result.status == "evaluated"
        steps.append(_Step(ingested.cycle_id, result, _alert_count(application)))
    ids = {
        row.source_asset_id: row.id
        for row in application.scalars(select(SolarString)).all()
    }
    return _Run(application, ids[_SUBJECT], ids[_SIBLING], steps)


def _alert_count(session: Session) -> int:
    session.expire_all()
    return int(session.scalar(select(func.count()).select_from(Alert)) or 0)


def _evaluation(
    session: Session, string_id: uuid.UUID, cycle_id: uuid.UUID
) -> AnomalyEvaluation:
    session.expire_all()
    row = session.scalar(
        select(AnomalyEvaluation).where(
            AnomalyEvaluation.string_id == string_id,
            AnomalyEvaluation.cycle_id == cycle_id,
        )
    )
    assert row is not None
    return row


def _outcomes(run: _Run, string_id: uuid.UUID) -> list[str]:
    return [
        _evaluation(run.application, string_id, step.cycle_id).outcome
        for step in run.steps
    ]


def _transition(evaluation: AnomalyEvaluation) -> dict[str, object]:
    assert evaluation.context_json is not None
    transitions = evaluation.context_json["transitions"]
    assert len(transitions) == 1
    return transitions[0]


def _state(
    session: Session, string_id: uuid.UUID
) -> AnomalyConfirmationState | None:
    session.expire_all()
    return session.scalar(
        select(AnomalyConfirmationState).where(
            AnomalyConfirmationState.string_id == string_id,
            AnomalyConfirmationState.fingerprint == LOW_CURRENT,
        )
    )


def _alerts(session: Session) -> list[Alert]:
    session.expire_all()
    return list(session.scalars(select(Alert)).all())


def _assert_low_current(evaluation: AnomalyEvaluation, current_a: float) -> None:
    assert evaluation.outcome == "abnormal"
    assert evaluation.fingerprint == LOW_CURRENT
    assert evaluation.actual_current_a == current_a
    assert evaluation.expected_current_a == _EXPECTED_A
    assert evaluation.deviation_ratio == current_a / _EXPECTED_A
    assert evaluation.baseline_level == "string"
    assert evaluation.baseline_confidence == "high"
    assert evaluation.ineligibility_reason is None


def _unmonitor_subject(session: Session) -> None:
    solar_string = session.scalar(
        select(SolarString).where(SolarString.source_asset_id == _SUBJECT)
    )
    assert solar_string is not None and solar_string.monitored
    solar_string.monitored = False
    session.commit()


def test_cloud_one_abnormal_cycle_never_creates_an_alert(
    tmp_path: Path, sessions: tuple[Session, Session]
) -> None:
    """Low for one cycle, then normal. A flag clears. No alert is opened."""
    run = _scenario(
        tmp_path,
        sessions,
        [
            _healthy(),
            _healthy(_CLOUD_CURRENT_A),
            _healthy(),
            _healthy(),
            _healthy(),
        ],
    )

    assert [step.alert_count for step in run.steps] == [0, 0, 0, 0, 0]
    assert _outcomes(run, run.subject_id) == [
        "normal",
        "abnormal",
        "normal",
        "normal",
        "normal",
    ]
    assert _outcomes(run, run.sibling_id) == ["normal"] * _CYCLES
    flagged = _evaluation(run.application, run.subject_id, run.steps[1].cycle_id)
    cleared = _evaluation(run.application, run.subject_id, run.steps[2].cycle_id)
    _assert_low_current(flagged, _CLOUD_CURRENT_A)
    assert flagged.observed_at == _at(1)
    assert _transition(flagged) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "none",
        "to_state": "potential",
        "consecutive_count": 1,
    }
    assert (run.steps[1].result.flags, run.steps[1].result.confirmations) == (1, 0)
    assert cleared.outcome == "normal"
    assert _transition(cleared) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "potential",
        "to_state": "none",
        "consecutive_count": 0,
    }
    state = _state(run.application, run.subject_id)
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)
    assert _alerts(run.application) == []


def test_sustained_fault_two_consecutive_cycles_create_exactly_one_alert(
    tmp_path: Path, sessions: tuple[Session, Session]
) -> None:
    """50% from cycle 2 through 4. One alert, refreshed, then recovered open."""
    fault = _healthy(_FAULT_CURRENT_A)
    run = _scenario(
        tmp_path,
        sessions,
        [_healthy(), fault, fault, fault, _healthy()],
    )

    assert [step.alert_count for step in run.steps] == [0, 0, 1, 1, 1]
    assert _outcomes(run, run.subject_id) == [
        "normal",
        "abnormal",
        "abnormal",
        "abnormal",
        "normal",
    ]
    assert _outcomes(run, run.sibling_id) == ["normal"] * _CYCLES
    flagged = _evaluation(run.application, run.subject_id, run.steps[1].cycle_id)
    confirmed = _evaluation(run.application, run.subject_id, run.steps[2].cycle_id)
    refreshed = _evaluation(run.application, run.subject_id, run.steps[3].cycle_id)
    recovered = _evaluation(run.application, run.subject_id, run.steps[4].cycle_id)
    _assert_low_current(flagged, _FAULT_CURRENT_A)
    _assert_low_current(confirmed, _FAULT_CURRENT_A)
    _assert_low_current(refreshed, _FAULT_CURRENT_A)
    assert _transition(flagged)["to_state"] == "potential"
    assert _transition(confirmed) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "potential",
        "to_state": "confirmed",
        "consecutive_count": 2,
    }
    assert _transition(refreshed) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "confirmed",
        "to_state": "confirmed",
        "consecutive_count": 3,
    }
    assert _transition(recovered) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "confirmed",
        "to_state": "none",
        "consecutive_count": 0,
    }
    assert run.steps[1].result.confirmations == 0
    assert run.steps[2].result.confirmations == 1
    assert run.steps[3].result.refreshes == 1
    assert run.steps[4].result.recoveries == 1
    alerts = _alerts(run.application)
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.string_id == run.subject_id
    assert alert.fingerprint == LOW_CURRENT
    assert alert.severity == "medium"
    assert alert.status == "open"
    assert alert.first_detected_at == flagged.observed_at == _at(1)
    assert alert.confirmed_at == confirmed.observed_at == _at(2)
    assert alert.last_seen_at == refreshed.observed_at == _at(3)
    assert alert.recovered_at == recovered.observed_at == _at(4)
    state = _state(run.application, run.subject_id)
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)


def test_stale_data_resets_the_flag_and_never_alerts(
    tmp_path: Path, sessions: tuple[Session, Session]
) -> None:
    """Readings stop after the flag. Later cycles are ineligible. No alert."""
    run = _scenario(
        tmp_path,
        sessions,
        [_healthy(), _healthy(_CLOUD_CURRENT_A), _MISSING, _MISSING, _MISSING],
    )

    assert [step.alert_count for step in run.steps] == [0, 0, 0, 0, 0]
    assert _outcomes(run, run.subject_id) == [
        "normal",
        "abnormal",
        "ineligible",
        "ineligible",
        "ineligible",
    ]
    flagged = _evaluation(run.application, run.subject_id, run.steps[1].cycle_id)
    assert _transition(flagged)["to_state"] == "potential"
    for step in run.steps[2:]:
        evaluation = _evaluation(run.application, run.subject_id, step.cycle_id)
        assert evaluation.ineligibility_reason in {"stale", "no_reading"}
    reset = _evaluation(run.application, run.subject_id, run.steps[2].cycle_id)
    assert _transition(reset) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "potential",
        "to_state": "none",
        "consecutive_count": 0,
    }
    state = _state(run.application, run.subject_id)
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)
    assert _alerts(run.application) == []


def test_night_is_ineligible_and_confirmation_stays_none(
    tmp_path: Path, sessions: tuple[Session, Session]
) -> None:
    """Irradiance under 200 never leaves a confirmation row at none."""
    run = _scenario(
        tmp_path,
        sessions,
        [_healthy()] * _CYCLES,
        irradiance=_NIGHT,
    )

    assert [step.alert_count for step in run.steps] == [0] * _CYCLES
    evaluations = run.application.scalars(select(AnomalyEvaluation)).all()
    assert len(evaluations) == _CYCLES * 2
    assert {row.outcome for row in evaluations} == {"ineligible"}
    assert {row.ineligibility_reason for row in evaluations} == {"night"}
    open_states = run.application.scalars(
        select(AnomalyConfirmationState).where(
            AnomalyConfirmationState.state != "none"
        )
    ).all()
    assert open_states == []
    assert _alerts(run.application) == []


def test_unmonitoring_a_flagged_string_resets_without_an_alert(
    tmp_path: Path, sessions: tuple[Session, Session]
) -> None:
    """monitored=false before cycle 3 clears the flag. The fault does not alert."""
    low = _healthy(_CLOUD_CURRENT_A)
    run = _scenario(
        tmp_path,
        sessions,
        [_healthy(), low, low, low, low],
        before={2: _unmonitor_subject},
    )

    assert [step.alert_count for step in run.steps] == [0, 0, 0, 0, 0]
    assert _outcomes(run, run.subject_id) == [
        "normal",
        "abnormal",
        "ineligible",
        "ineligible",
        "ineligible",
    ]
    assert _outcomes(run, run.sibling_id) == ["normal"] * _CYCLES
    flagged = _evaluation(run.application, run.subject_id, run.steps[1].cycle_id)
    reset = _evaluation(run.application, run.subject_id, run.steps[2].cycle_id)
    assert _transition(flagged)["to_state"] == "potential"
    assert reset.ineligibility_reason == "not_monitored"
    assert _transition(reset) == {
        "fingerprint": LOW_CURRENT,
        "from_state": "potential",
        "to_state": "none",
        "consecutive_count": 0,
    }
    for step in run.steps[3:]:
        evaluation = _evaluation(run.application, run.subject_id, step.cycle_id)
        assert evaluation.ineligibility_reason == "not_monitored"
        assert evaluation.context_json is None
    state = _state(run.application, run.subject_id)
    assert state is not None
    assert (state.state, state.consecutive_count) == ("none", 0)
    assert _alerts(run.application) == []
