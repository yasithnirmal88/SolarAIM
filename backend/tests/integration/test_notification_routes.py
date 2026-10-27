import os
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import get_settings
from app.main import create_app
from app.models.application.alert import Alert
from app.models.application.notification import NotificationHistory
from app.models.application.user import User
from app.repositories.configuration import ConfigurationRepository
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from app.services.notifications.channel import DeliveryResult, NotificationMessage
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_CALLER = user_id(MASTER_USERNAME)
_WHEN = datetime(2026, 10, 27, 2, 0, tzinfo=UTC)


def _app_settings():
    return get_settings().model_copy(
        update={
            "source_adapter": "fake",
            "smtp_host": "",
            "smtp_from": "",
            "frontend_base_url": "http://localhost:5173",
        }
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings=_app_settings())) as test_client:
        yield test_client


@pytest.fixture
def headers(application_session: Session, client: TestClient) -> dict[str, str]:
    del client
    password = os.environ["SEED_MASTER_PASSWORD"]
    user = UserRepository(application_session).add(
        User(
            id=_CALLER,
            username=MASTER_USERNAME,
            email=None,
            password_hash=hash_password(password),
            active=True,
        )
    )
    assign_role(application_session, user.id)
    application_session.commit()
    return {}


@pytest.fixture
def token(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    del headers
    password = os.environ["SEED_MASTER_PASSWORD"]
    response = client.post(
        "/api/v1/auth/login",
        json={"username": MASTER_USERNAME, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _alert(session: Session, asset_factory: AssetFactory) -> Alert:
    solar_string = asset_factory.string()
    alert = Alert(
        string_id=solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="high",
        first_detected_at=_WHEN,
        confirmed_at=_WHEN,
        last_seen_at=_WHEN,
    )
    session.add(alert)
    session.commit()
    return alert


def test_notification_configuration_round_trip(
    client: TestClient, token: dict[str, str]
) -> None:
    listed = client.get("/api/v1/configuration/notifications", headers=token)

    assert listed.status_code == 200
    values = {item["key"]: item["value"] for item in listed.json()["items"]}
    assert values == {
        "recipients": [],
        "min_severity": "low",
        "notify_recovery": False,
        "delivery_mode": "immediate",
    }

    updated = client.put(
        "/api/v1/configuration/notifications/min_severity",
        headers=token,
        json={"value": "high"},
    )
    recipients = client.put(
        "/api/v1/configuration/notifications/recipients",
        headers=token,
        json={"value": ["ops@example.com", "ops@example.com"]},
    )
    rejected = client.put(
        "/api/v1/configuration/notifications/recipients",
        headers=token,
        json={"value": ["not-an-email"]},
    )

    assert updated.status_code == 200
    assert updated.json()["value"] == "high"
    assert recipients.status_code == 200
    assert recipients.json()["value"] == ["ops@example.com"]
    assert rejected.status_code == 400

    digest = client.put(
        "/api/v1/configuration/notifications/delivery_mode",
        headers=token,
        json={"value": "hourly_digest"},
    )
    bad_mode = client.put(
        "/api/v1/configuration/notifications/delivery_mode",
        headers=token,
        json={"value": "daily"},
    )
    assert digest.status_code == 200
    assert digest.json()["value"] == "hourly_digest"
    assert bad_mode.status_code == 400


def test_alert_notification_history_and_test_send(
    client: TestClient,
    token: dict[str, str],
    application_session: Session,
    asset_factory: AssetFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alert = _alert(application_session, asset_factory)
    missing = client.get(
        f"/api/v1/alerts/{alert.id}/notifications", headers=token
    )
    assert missing.status_code == 200
    assert missing.json()["items"] == []

    application_session.add(
        NotificationHistory(
            alert_id=alert.id,
            channel="email",
            recipient="ops@example.com",
            status="pending",
            attempts=1,
            last_error="mailbox unavailable",
        )
    )
    application_session.commit()
    found = client.get(
        f"/api/v1/alerts/{alert.id}/notifications", headers=token
    )
    assert found.status_code == 200
    item = found.json()["items"][0]
    assert item["recipient"] == "ops@example.com"
    assert item["status"] == "pending"
    assert item["attempts"] == 1
    assert item["last_error"] == "mailbox unavailable"
    assert item["channel"] == "email"

    unknown = client.get(
        "/api/v1/alerts/99999999-9999-4999-8999-999999999999/notifications",
        headers=token,
    )
    assert unknown.status_code == 404

    empty = client.post("/api/v1/operations/test-notification", headers=token)
    assert empty.status_code == 400

    ConfigurationRepository(application_session).upsert(
        "notifications", "recipients", ["ops@example.com"]
    )
    application_session.commit()
    unconfigured = client.post(
        "/api/v1/operations/test-notification", headers=token
    )
    assert unconfigured.status_code == 200
    assert unconfigured.json()["results"] == [
        {
            "recipient": "ops@example.com",
            "status": "failed",
            "error": "smtp host is not configured",
        }
    ]

    sent: list[NotificationMessage] = []

    def _send(self: object, message: NotificationMessage) -> DeliveryResult:
        del self
        sent.append(message)
        return DeliveryResult(ok=True, error=None)

    monkeypatch.setattr(
        "app.services.notifications.channel.EmailChannel.send", _send
    )
    delivered = client.post(
        "/api/v1/operations/test-notification", headers=token
    )
    assert delivered.status_code == 200
    assert delivered.json()["results"][0]["status"] == "sent"
    assert sent[0].subject == "SolarAIM test notification"
    application_session.expire_all()
    stored = application_session.scalar(
        select(func.count()).select_from(NotificationHistory)
    )
    assert stored == 1
