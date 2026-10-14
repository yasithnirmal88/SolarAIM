import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.core.events import ConfirmedAlertEvent
from app.models.application.audit import AuditRecord
from app.models.application.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.services.alerts.service import AlertService
from app.services.maintenance.service import MaintenanceService
from tests.conftest import AssetFactory

_DETECTED = datetime(2026, 9, 28, 5, 35, tzinfo=UTC)
_CONFIRMED = datetime(2026, 9, 28, 5, 45, tzinfo=UTC)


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


def _open_alert(session: Session, string_id: uuid.UUID) -> uuid.UUID:
    AlertService(session).on_confirmed(
        ConfirmedAlertEvent(
            string_id=string_id,
            fingerprint="low_current",
            severity="medium",
            cycle_id=uuid.uuid4(),
            first_detected_at=_DETECTED,
            confirmed_at=_CONFIRMED,
        )
    )
    from app.repositories.alerts import AlertRepository

    alert = AlertRepository(session).get_active(string_id, "low_current")
    assert alert is not None
    return alert.id


def _audits(session: Session, task_id: uuid.UUID) -> list[AuditRecord]:
    return AuditRepository(session).list_by_resource(
        "maintenance_task", str(task_id)
    )


def test_create_from_alert_links_alert_and_string(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    alert_id = _open_alert(application_session, string_id)
    service = MaintenanceService(application_session)

    task = service.create_from_alert(
        alert_id, master, "Inspect string", description="follow up"
    )

    assert task.alert_id == alert_id
    assert task.asset_type == "string"
    assert task.asset_id == string_id
    assert task.status == "open"
    assert task.title == "Inspect string"
    assert task.description == "follow up"
    audits = _audits(application_session, task.id)
    assert len(audits) == 1
    assert audits[0].action == "maintenance.create"
    assert audits[0].user_id == master


def test_create_for_missing_asset_raises(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    asset_factory.string()
    master = _master(application_session)
    service = MaintenanceService(application_session)

    with pytest.raises(NotFoundError):
        service.create_for_asset("string", uuid.uuid4(), master, "orphan task")


def test_create_for_asset_and_list_filters(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    other = asset_factory.string().id
    master = _master(application_session)
    service = MaintenanceService(application_session)

    first = service.create_for_asset("string", string_id, master, "task one")
    second = service.create_for_asset("string", other, master, "task two")
    service.start(second.id, master)

    by_asset = service.list(asset_type="string", asset_id=string_id)
    assert [row.id for row in by_asset] == [first.id]

    open_only = service.list(status="open")
    assert {row.id for row in open_only} == {first.id}

    in_progress = service.list(status="in_progress")
    assert [row.id for row in in_progress] == [second.id]


def test_start_and_complete_transitions(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = MaintenanceService(application_session)
    task = service.create_for_asset("string", string_id, master, "work")

    started = service.start(task.id, master)
    assert started.status == "in_progress"
    audits = _audits(application_session, task.id)
    assert [record.action for record in audits] == [
        "maintenance.create",
        "maintenance.start",
    ]
    assert audits[1].context_json == {
        "from_status": "open",
        "to_status": "in_progress",
    }

    completed = service.complete(task.id, master, "replaced connector")
    assert completed.status == "completed"
    assert completed.completion_note == "replaced connector"
    audits = _audits(application_session, task.id)
    assert audits[-1].action == "maintenance.complete"
    assert audits[-1].context_json == {
        "from_status": "in_progress",
        "to_status": "completed",
        "note": "replaced connector",
    }


def test_complete_from_open_is_allowed(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = MaintenanceService(application_session)
    task = service.create_for_asset("string", string_id, master, "quick fix")

    completed = service.complete(task.id, master, "done without start")

    assert completed.status == "completed"
    assert completed.completion_note == "done without start"
    audits = _audits(application_session, task.id)
    assert audits[-1].context_json["from_status"] == "open"


def test_complete_from_completed_raises(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = MaintenanceService(application_session)
    task = service.create_for_asset("string", string_id, master, "done once")
    service.complete(task.id, master, "finished")

    with pytest.raises(InvalidTransitionError):
        service.complete(task.id, master, "again")

    assert len(_audits(application_session, task.id)) == 2


@pytest.mark.parametrize("note", ["", "   ", "\n"])
def test_blank_completion_note_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    note: str,
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    service = MaintenanceService(application_session)
    task = service.create_for_asset("string", string_id, master, "needs note")

    with pytest.raises(ValidationError):
        service.complete(task.id, master, note)

    application_session.refresh(task)
    assert task.status == "open"
    assert task.completion_note is None
    assert len(_audits(application_session, task.id)) == 1


def test_complete_does_not_change_alert(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    string_id = asset_factory.string().id
    master = _master(application_session)
    alert_id = _open_alert(application_session, string_id)
    from app.repositories.alerts import AlertRepository

    alert_before = AlertRepository(application_session).get(alert_id)
    assert alert_before is not None
    assert alert_before.status == "open"

    service = MaintenanceService(application_session)
    task = service.create_from_alert(alert_id, master, "fix string")
    service.complete(task.id, master, "work finished")

    alert_after = AlertRepository(application_session).get(alert_id)
    assert alert_after is not None
    assert alert_after.status == "open"
    assert alert_after.resolved_at is None
