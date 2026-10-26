"""Alert recipients are configured addresses plus opted-in users."""

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application.user import User
from app.repositories.configuration import ConfigurationRepository
from app.repositories.users import UserRepository
from app.services.notifications.config import CATEGORY, RECIPIENTS
from app.services.notifications.service import NotificationService


def test_recipients_union_includes_opted_in_active_users(
    application_session: Session,
) -> None:
    ConfigurationRepository(application_session).upsert(
        CATEGORY, RECIPIENTS, ["ops@example.com", "ops@example.com"]
    )
    users = UserRepository(application_session)
    users.add(
        User(
            username="opted-in",
            email="opted-in@example.com",
            password_hash="hash",
            active=True,
            receive_alert_emails=True,
        )
    )
    users.add(
        User(
            username="opted-out",
            email="opted-out@example.com",
            password_hash="hash",
            active=True,
            receive_alert_emails=False,
        )
    )
    users.add(
        User(
            username="inactive",
            email="inactive@example.com",
            password_hash="hash",
            active=False,
            receive_alert_emails=True,
        )
    )
    users.add(
        User(
            username="no-email",
            email=None,
            password_hash="hash",
            active=True,
            receive_alert_emails=True,
        )
    )
    application_session.flush()

    recipients = NotificationService(
        application_session, get_settings()
    )._recipients()

    assert recipients == ["ops@example.com", "opted-in@example.com"]
