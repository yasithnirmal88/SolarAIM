import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.application.alert import Alert
from app.models.application.notification import NotificationHistory
from app.repositories.notifications import NotificationHistoryRepository
from tests.conftest import AssetFactory

_WHEN = datetime(2026, 10, 27, 2, 0, tzinfo=UTC)


def _alert(session: Session, asset_factory: AssetFactory) -> Alert:
    solar_string = asset_factory.string()
    alert = Alert(
        string_id=solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        first_detected_at=_WHEN,
        confirmed_at=_WHEN,
        last_seen_at=_WHEN,
    )
    session.add(alert)
    session.flush()
    return alert


def test_append_and_update_status(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    alert = _alert(application_session, asset_factory)
    repository = NotificationHistoryRepository(application_session)

    row = repository.append(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="ops@example.com",
            status="pending",
            attempts=0,
        )
    )
    updated = repository.update_status(
        row.id, status="sent", attempts=1, last_error=None
    )

    assert updated.status == "sent"
    assert updated.attempts == 1
    assert updated.last_error is None
    listed = repository.list_for_alert(alert.id)
    assert [item.id for item in listed] == [row.id]
    assert repository.list_pending(5) == []


def test_pending_list_stops_at_the_attempt_cap(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    alert = _alert(application_session, asset_factory)
    repository = NotificationHistoryRepository(application_session)
    pending = repository.append(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="one@example.com",
            status="pending",
            attempts=4,
        )
    )
    repository.append(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="two@example.com",
            status="pending",
            attempts=5,
        )
    )
    repository.append(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="three@example.com",
            status="sent",
            attempts=1,
        )
    )

    rows = repository.list_pending(5)

    assert [row.id for row in rows] == [pending.id]


def test_status_and_attempt_checks(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    alert = _alert(application_session, asset_factory)
    application_session.add(
        NotificationHistory(
            id=uuid.uuid4(),
            alert_id=alert.id,
            channel="email",
            recipient="ops@example.com",
            status="queued",
            attempts=0,
        )
    )
    with pytest.raises(IntegrityError):
        application_session.flush()
    application_session.rollback()

    alert = _alert(application_session, asset_factory)
    application_session.add(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="ops@example.com",
            status="pending",
            attempts=-1,
        )
    )
    with pytest.raises(IntegrityError):
        application_session.flush()
    application_session.rollback()
