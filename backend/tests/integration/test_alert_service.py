import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.core.events import ConfirmedAlertEvent
from app.models.application.alert import Alert
from app.models.application.audit import AuditRecord
from app.models.application.user import User
from app.repositories.alerts import AlertRepository
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.services.alerts.service import AlertService
from tests.conftest import AssetFactory

_DETECTED = datetime(2026, 9, 28, 5, 35, tzinfo=UTC)
_CONFIRMED = datetime(2026, 9, 28, 5, 45, tzinfo=UTC)


def _event(
    string_id: uuid.UUID,
    *,
    severity: str = "medium",
    cycle_id: uuid.UUID | None = None,
    first_detected_at: datetime = _DETECTED,
    confirmed_at: datetime = _CONFIRMED,
) -> ConfirmedAlertEvent:
    return ConfirmedAlertEvent(
        string_id=string_id,
        fingerprint="low_current",
        severity=severity,
        cycle_id=uuid.uuid4() if cycle_id is None else cycle_id,
        first_detected_at=first_detected_at,
        confirmed_at=confirmed_at,
    )


def _master(session: Session) -> uuid.UUID:
    master = user_id(MASTER_USERNAME)
    if UserRepository(session).get(master) is None:
        UserRepository(session).add(
            User(
                id=master,
                username=MASTER_USERNAME,
                password_hash="test-hash",
                active=True,
            )
        )
    return master


def _active(session: Session, string_id: uuid.UUID) -> Alert | None:
    return AlertRepository(session).get_active(string_id, "low_current")


def _audits(session: Session, alert_id: uuid.UUID) -> list[AuditRecord]:
    return AuditRepository(session).list_by_resource("alert", str(alert_id))


def test_on_confirmed_creates_then_refreshes(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id, severity="low"))
    later = _CONFIRMED + timedelta(minutes=10)
    service.on_confirmed(
        _event(string_id, severity="high", confirmed_at=later, cycle_id=uuid.uuid4())
    )

    rows = list(
        application_session.scalars(
            select(Alert).where(Alert.string_id == string_id)
        )
    )
    assert len(rows) == 1
    alert = rows[0]
    assert alert.status == "open"
    assert alert.severity == "high"
    assert alert.first_detected_at == _DETECTED
    assert alert.confirmed_at == _CONFIRMED
    assert alert.last_seen_at == later
    assert alert.recovered_at is None
    assert _audits(application_session, alert.id) == []


def test_concurrent_confirmations_leave_one_active_alert(
    committed_application_sessions: sessionmaker[Session],
) -> None:
    with committed_application_sessions() as setup:
        string_id = AssetFactory(setup).string().id
        setup.commit()
    event = _event(string_id)
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def confirm() -> None:
        try:
            with committed_application_sessions() as session:
                barrier.wait(timeout=5)
                AlertService(session).on_confirmed(event)
                session.commit()
        except BaseException as exc:
            errors.append(exc)

    workers = [threading.Thread(target=confirm) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=10)

    assert errors == []
    assert all(not worker.is_alive() for worker in workers)
    with committed_application_sessions() as check:
        rows = list(check.scalars(select(Alert).where(Alert.string_id == string_id)))
    assert len(rows) == 1
    assert rows[0].status == "open"
    assert rows[0].fingerprint == "low_current"


def test_refresh_raises_severity_and_never_lowers_it(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id, severity="low"))
    seen = _CONFIRMED + timedelta(minutes=10)
    service.refresh(string_id, "low_current", seen, "medium")

    alert = _active(application_session, string_id)
    assert alert is not None
    assert alert.severity == "medium"
    assert alert.last_seen_at == seen

    later = seen + timedelta(minutes=10)
    service.refresh(string_id, "low_current", later, "low")
    application_session.refresh(alert)
    assert alert.severity == "medium"
    assert alert.last_seen_at == later


def test_refresh_clears_recovered_at(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    recovered_at = _CONFIRMED + timedelta(minutes=10)
    service.mark_recovered(string_id, "low_current", recovered_at)
    seen = recovered_at + timedelta(minutes=10)
    service.refresh(string_id, "low_current", seen, "low")

    alert = _active(application_session, string_id)
    assert alert is not None
    assert alert.recovered_at is None
    assert alert.status == "open"
    assert alert.severity == "medium"
    assert alert.last_seen_at == seen


def test_mark_recovered_sets_the_time_and_leaves_status(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    recovered_at = _CONFIRMED + timedelta(minutes=10)

    service.mark_recovered(string_id, "low_current", recovered_at)

    alert = _active(application_session, string_id)
    assert alert is not None
    assert alert.recovered_at == recovered_at
    assert alert.status == "open"


def test_mark_recovered_does_nothing_without_an_active_alert(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)

    service.mark_recovered(string_id, "low_current", _CONFIRMED)

    assert _active(application_session, string_id) is None
    assert (
        application_session.scalar(select(Alert).where(Alert.string_id == string_id))
        is None
    )


def test_acknowledge_then_resolve_writes_one_audit_row_each(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    alert = _active(application_session, string_id)
    assert alert is not None
    assert _audits(application_session, alert.id) == []

    acknowledged = service.acknowledge(alert.id, master)

    assert acknowledged.status == "acknowledged"
    assert acknowledged.acknowledged_by == master
    assert acknowledged.acknowledged_at is not None
    audits = _audits(application_session, alert.id)
    assert len(audits) == 1
    assert audits[0].user_id == master
    assert audits[0].action == "alert.acknowledge"
    assert audits[0].resource_type == "alert"
    assert audits[0].resource_id == str(alert.id)
    assert audits[0].context_json == {
        "from_status": "open",
        "to_status": "acknowledged",
    }

    resolved = service.resolve(alert.id, master, "replaced the fuse")

    assert resolved.status == "resolved"
    assert resolved.resolved_by == master
    assert resolved.resolved_at is not None
    assert resolved.resolution_note == "replaced the fuse"
    audits = _audits(application_session, alert.id)
    assert [record.action for record in audits] == [
        "alert.acknowledge",
        "alert.resolve",
    ]
    assert audits[1].context_json == {
        "from_status": "acknowledged",
        "to_status": "resolved",
        "note": "replaced the fuse",
    }


def test_resolve_from_open_writes_one_audit_row(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    alert = _active(application_session, string_id)
    assert alert is not None

    resolved = service.resolve(alert.id, master, "checked the string")

    assert resolved.status == "resolved"
    audits = _audits(application_session, alert.id)
    assert len(audits) == 1
    assert audits[0].action == "alert.resolve"
    assert audits[0].context_json == {
        "from_status": "open",
        "to_status": "resolved",
        "note": "checked the string",
    }


def test_invalid_transitions_raise_and_write_no_audit(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    alert = _active(application_session, string_id)
    assert alert is not None
    service.acknowledge(alert.id, master)

    with pytest.raises(InvalidTransitionError):
        service.acknowledge(alert.id, master)
    assert len(_audits(application_session, alert.id)) == 1

    service.resolve(alert.id, master, "done")
    with pytest.raises(InvalidTransitionError):
        service.acknowledge(alert.id, master)
    with pytest.raises(InvalidTransitionError):
        service.resolve(alert.id, master, "again")

    assert [record.action for record in _audits(application_session, alert.id)] == [
        "alert.acknowledge",
        "alert.resolve",
    ]
    application_session.refresh(alert)
    assert alert.status == "resolved"


def test_unknown_alert_raises_not_found(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    asset_factory.string()
    master = _master(application_session)
    service = AlertService(application_session)
    missing = uuid.uuid4()

    with pytest.raises(NotFoundError):
        service.acknowledge(missing, master)
    with pytest.raises(NotFoundError):
        service.resolve(missing, master, "done")


@pytest.mark.parametrize("note", ["", "   ", "\n"])
def test_blank_resolve_note_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    note: str,
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id))
    alert = _active(application_session, string_id)
    assert alert is not None

    with pytest.raises(ValidationError):
        service.resolve(alert.id, master, note)

    application_session.refresh(alert)
    assert alert.status == "open"
    assert alert.resolution_note is None
    assert _audits(application_session, alert.id) == []


def test_confirmation_after_resolve_opens_a_second_alert(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = AlertService(application_session)
    service.on_confirmed(_event(string_id, severity="medium"))
    alert = _active(application_session, string_id)
    assert alert is not None
    service.resolve(alert.id, master, "cleared")
    later = _CONFIRMED + timedelta(minutes=10)
    service.on_confirmed(
        _event(string_id, severity="high", confirmed_at=later, cycle_id=uuid.uuid4())
    )

    rows = list(
        application_session.scalars(
            select(Alert)
            .where(Alert.string_id == string_id)
            .order_by(Alert.confirmed_at, Alert.id)
        )
    )
    assert len(rows) == 2
    assert rows[0].id == alert.id
    assert rows[0].status == "resolved"
    assert rows[1].status == "open"
    assert rows[1].severity == "high"
    assert rows[1].confirmed_at == later
    assert _active(application_session, string_id) is rows[1]


def test_naive_datetimes_raise(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    service = AlertService(application_session)
    naive = datetime(2026, 9, 28, 5, 35)

    with pytest.raises(ValueError, match="first_detected_at"):
        service.on_confirmed(_event(string_id, first_detected_at=naive))
    with pytest.raises(ValueError, match="seen_at"):
        service.refresh(string_id, "low_current", naive, "low")
    with pytest.raises(ValueError, match="at"):
        service.mark_recovered(string_id, "low_current", naive)
