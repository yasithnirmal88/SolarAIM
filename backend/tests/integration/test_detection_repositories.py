import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.application.alert import Alert
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.baseline import BaselineProfile
from app.models.application.ingestion import IngestionCycle
from app.models.application.maintenance import MaintenanceTask
from app.repositories.alerts import AlertRepository
from app.repositories.anomaly import AnomalyRepository
from app.repositories.assets import AssetRepository
from app.repositories.base import RepositoryError
from app.repositories.baselines import BaselineRepository
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.repositories.maintenance import MaintenanceRepository

_START = datetime(2026, 9, 28, 4, 0, tzinfo=UTC)


def _string(session: Session) -> SolarString:
    assets = AssetRepository(session)
    plant = assets.add_plant(
        Plant(code="dolahena", name="Plant 1", timezone="Asia/Colombo")
    )
    inverter = assets.add_inverter(
        Inverter(plant_id=plant.id, code="mdb1-inverter-01", name="Inverter 1")
    )
    return assets.add_string(
        SolarString(inverter_id=inverter.id, code="pv01", name="PV1", input_index=1)
    )


def _cycle(session: Session, offset: int = 0) -> IngestionCycle:
    window_start = _START + timedelta(minutes=10 * offset)
    return IngestionCycleRepository(session).add(
        IngestionCycle(
            source_key="mock",
            window_start=window_start,
            window_end=window_start + timedelta(minutes=10),
            started_at=window_start,
            status="succeeded",
        )
    )


def _profile(string_id: uuid.UUID, version: int = 1) -> BaselineProfile:
    return BaselineProfile(
        string_id=string_id,
        irradiance_bucket=600,
        hour_of_day_local=11,
        month=9,
        version=version,
        expected_current_a=8.0,
        p10_current_a=7.0,
        p90_current_a=9.0,
        sample_count=20,
        built_from_start=_START - timedelta(days=60),
        built_from_end=_START,
        built_at=_START,
    )


def _alert(
    string_id: uuid.UUID, fingerprint: str = "low_current", status: str = "open"
) -> Alert:
    return Alert(
        string_id=string_id,
        fingerprint=fingerprint,
        status=status,
        severity="medium",
        first_detected_at=_START,
        confirmed_at=_START + timedelta(minutes=10),
        last_seen_at=_START + timedelta(minutes=10),
    )


def test_baseline_cell_version_is_unique(application_session: Session) -> None:
    solar_string = _string(application_session)
    repo = BaselineRepository(application_session)
    repo.add(_profile(solar_string.id, version=1))

    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.add(_profile(solar_string.id, version=1))

    repo.add(_profile(solar_string.id, version=2))
    assert repo.latest_version([solar_string.id]) == 2


def test_baseline_lookup_uses_only_the_effective_version(
    application_session: Session,
) -> None:
    solar_string = _string(application_session)
    repo = BaselineRepository(application_session)
    assert repo.latest_version([solar_string.id]) == 0
    older = repo.add(_profile(solar_string.id, version=1))
    newer = repo.add(_profile(solar_string.id, version=2))
    cell = (solar_string.id, 600, 11, 9)

    assert repo.get_effective_cell(*cell) is None

    repo.set_effective_version(1, [solar_string.id])
    assert repo.get_effective_cell(*cell) is older

    repo.set_effective_version(2, [solar_string.id])
    application_session.refresh(older)
    assert repo.get_effective_cell(*cell) is newer
    assert older.effective is False
    assert repo.get_effective_cell(solar_string.id, 700, 11, 9) is None


def test_evaluations_are_listed_per_string_and_cycle(
    application_session: Session,
) -> None:
    solar_string = _string(application_session)
    first_cycle = _cycle(application_session, 0)
    second_cycle = _cycle(application_session, 1)
    repo = AnomalyRepository(application_session)
    evaluation = repo.add_evaluation(
        AnomalyEvaluation(
            string_id=solar_string.id,
            cycle_id=first_cycle.id,
            outcome="abnormal",
            fingerprint="low_current",
            severity="medium",
        )
    )
    repo.add_evaluation(
        AnomalyEvaluation(
            string_id=solar_string.id,
            cycle_id=second_cycle.id,
            outcome="ineligible",
            ineligibility_reason="night",
        )
    )

    assert repo.list_evaluations(solar_string.id, first_cycle.id) == [evaluation]
    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.add_evaluation(
            AnomalyEvaluation(
                string_id=solar_string.id,
                cycle_id=first_cycle.id,
                outcome="unknown",
            )
        )


def test_confirmation_state_is_unique_per_string_and_fingerprint(
    application_session: Session,
) -> None:
    solar_string = _string(application_session)
    repo = AnomalyRepository(application_session)

    created = repo.get_or_create_state_for_update(solar_string.id, "low_current")
    assert created.state == "none"
    assert created.consecutive_count == 0

    again = repo.get_or_create_state_for_update(solar_string.id, "low_current")
    other = repo.get_or_create_state_for_update(solar_string.id, "zero_current")
    assert again.id == created.id
    assert other.id != created.id

    application_session.add(
        AnomalyConfirmationState(string_id=solar_string.id, fingerprint="low_current")
    )
    with pytest.raises(IntegrityError):
        application_session.flush()


def test_confirmation_state_rejects_a_missing_string(
    application_session: Session,
) -> None:
    repo = AnomalyRepository(application_session)

    with pytest.raises(RepositoryError, match="string does not exist"):
        repo.get_or_create_state_for_update(uuid.uuid4(), "low_current")


def test_locked_state_update_waits_for_the_other_session(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    with committed_application_sessions() as setup:
        string_id = _string(setup).id
        cycle_id = _cycle(setup).id
        AnomalyRepository(setup).get_or_create_state_for_update(
            string_id, "low_current"
        )
        setup.commit()

    seen_by_second: list[int] = []
    second_started = threading.Event()

    def second_session_increments() -> None:
        with committed_application_sessions() as second:
            second_started.set()
            state = AnomalyRepository(second).get_or_create_state_for_update(
                string_id, "low_current"
            )
            seen_by_second.append(state.consecutive_count)
            state.consecutive_count += 1
            state.state = "confirmed"
            second.commit()

    with committed_application_sessions() as first:
        state = AnomalyRepository(first).get_or_create_state_for_update(
            string_id, "low_current"
        )
        worker = threading.Thread(target=second_session_increments)
        worker.start()
        assert second_started.wait(timeout=5)
        worker.join(timeout=0.5)
        assert worker.is_alive(), "second session did not wait for the row lock"

        state.consecutive_count += 1
        state.state = "potential"
        state.first_abnormal_cycle_id = cycle_id
        state.last_abnormal_cycle_id = cycle_id
        first.commit()

    worker.join(timeout=5)
    assert not worker.is_alive()
    assert seen_by_second == [1]

    with committed_application_sessions() as check:
        final = AnomalyRepository(check).get_or_create_state_for_update(
            string_id, "low_current"
        )
        assert final.consecutive_count == 2
        assert final.state == "confirmed"
        assert final.first_abnormal_cycle_id == cycle_id


def test_second_active_alert_for_the_same_fingerprint_fails(
    application_session: Session,
) -> None:
    solar_string = _string(application_session)
    repo = AlertRepository(application_session)
    first = repo.add(_alert(solar_string.id))

    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.add(_alert(solar_string.id))
    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.add(_alert(solar_string.id, status="acknowledged"))

    other = repo.add(_alert(solar_string.id, fingerprint="zero_current"))
    assert repo.get_active(solar_string.id, "low_current") is first
    assert repo.get_active(solar_string.id, "zero_current") is other
    assert repo.get(first.id) is first


def test_resolved_alert_allows_a_new_active_alert(
    application_session: Session,
) -> None:
    solar_string = _string(application_session)
    repo = AlertRepository(application_session)
    resolved = repo.add(_alert(solar_string.id, status="resolved"))
    repo.add(_alert(solar_string.id, status="resolved"))

    assert repo.get_active(solar_string.id, "low_current") is None
    reopened = repo.add(_alert(solar_string.id))
    assert repo.get_active(solar_string.id, "low_current") is reopened
    assert reopened.id != resolved.id


def test_maintenance_tasks_by_alert_and_asset(application_session: Session) -> None:
    solar_string = _string(application_session)
    alert = AlertRepository(application_session).add(_alert(solar_string.id))
    repo = MaintenanceRepository(application_session)
    linked = repo.add(
        MaintenanceTask(
            asset_type="string",
            asset_id=solar_string.id,
            alert_id=alert.id,
            title="Inspect PV1",
        )
    )
    standalone = repo.add(
        MaintenanceTask(
            asset_type="string", asset_id=solar_string.id, title="Clean panels"
        )
    )

    assert repo.get(linked.id) is linked
    assert linked.status == "open"
    assert repo.list_by_alert(alert.id) == [linked]
    assert {task.id for task in repo.list_by_asset("string", solar_string.id)} == {
        linked.id,
        standalone.id,
    }
    assert repo.list_by_asset("inverter", solar_string.id) == []


@pytest.mark.parametrize(
    "overrides",
    [{"status": "cancelled"}, {"asset_type": "logger"}, {"alert_id": uuid.uuid4()}],
)
def test_maintenance_rejects_invalid_rows(
    application_session: Session, overrides: dict[str, object]
) -> None:
    repo = MaintenanceRepository(application_session)
    values: dict[str, object] = {
        "asset_type": "string",
        "asset_id": uuid.uuid4(),
        "title": "Inspect",
        **overrides,
    }

    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.add(MaintenanceTask(**values))
