"""Alert grouping, shelving and the hourly notification digest."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import Settings, get_settings
from app.core.events import ConfirmedAlertEvent
from app.main import create_app
from app.models.application.alert import Alert
from app.models.application.notification import NotificationHistory
from app.models.application.user import User
from app.repositories.audit import AuditRepository
from app.repositories.configuration import ConfigurationRepository
from app.repositories.users import UserRepository
from app.services.alerts.service import AlertService, is_shelved
from app.services.auth.roles import ROLE_OPERATOR, ROLE_VIEWER
from app.services.auth.service import hash_password
from app.services.notifications.channel import DeliveryResult, NotificationMessage
from app.services.notifications.service import NotificationService
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_PLANTS = "/api/v1/plants"
_ALERTS = "/api/v1/alerts"
_MISSING = uuid.UUID("00000000-0000-0000-0000-000000000001")
_CALLER = user_id(MASTER_USERNAME)
_T0 = datetime(2026, 10, 20, 4, 0, tzinfo=UTC)


def _app_settings() -> Settings:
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


def _add_user(session: Session, username: str, role: str | None) -> uuid.UUID:
    user = UserRepository(session).add(
        User(
            id=user_id(username),
            username=username,
            email=None,
            password_hash=hash_password(os.environ["SEED_MASTER_PASSWORD"]),
            active=True,
        )
    )
    if role is None:
        assign_role(session, user.id)
    else:
        assign_role(session, user.id, role)
    session.commit()
    return user.id


def _login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={
            "username": username,
            "password": os.environ["SEED_MASTER_PASSWORD"],
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def headers(application_session: Session, client: TestClient) -> dict[str, str]:
    _add_user(application_session, MASTER_USERNAME, None)
    return _login(client, MASTER_USERNAME)


def _alert(
    session: Session,
    string_id: uuid.UUID,
    *,
    fingerprint: str = "low_current",
    status: str = "open",
    severity: str = "medium",
    confirmed_at: datetime = _T0,
    first_detected_at: datetime | None = None,
    last_seen_at: datetime | None = None,
) -> Alert:
    alert = Alert(
        string_id=string_id,
        fingerprint=fingerprint,
        status=status,
        severity=severity,
        first_detected_at=first_detected_at or confirmed_at,
        confirmed_at=confirmed_at,
        last_seen_at=last_seen_at or confirmed_at,
    )
    session.add(alert)
    session.flush()
    return alert


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --- grouping ---------------------------------------------------------------


def test_alert_groups_count_and_span_per_string_and_type(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    first = asset_factory.string(inverter)
    second = asset_factory.string(inverter)
    elsewhere = asset_factory.string()
    hour = timedelta(hours=1)
    _alert(
        application_session,
        first.id,
        status="resolved",
        severity="high",
        confirmed_at=_T0,
        first_detected_at=_T0 - timedelta(minutes=10),
    )
    _alert(application_session, first.id, status="resolved", confirmed_at=_T0 + hour)
    newest = _alert(
        application_session,
        first.id,
        status="open",
        severity="low",
        confirmed_at=_T0 + 3 * hour,
        last_seen_at=_T0 + 4 * hour,
    )
    zero = _alert(
        application_session,
        first.id,
        fingerprint="zero_current",
        confirmed_at=_T0 + 2 * hour,
    )
    other = _alert(application_session, second.id, confirmed_at=_T0 + 5 * hour)
    _alert(application_session, elsewhere.id, confirmed_at=_T0 + 6 * hour)
    application_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/alert-groups", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    groups = body["items"]
    assert [(g["string_id"], g["fingerprint"]) for g in groups] == [
        (str(second.id), "low_current"),
        (str(first.id), "low_current"),
        (str(first.id), "zero_current"),
    ]
    assert groups[0]["count"] == 1
    assert groups[0]["latest"]["id"] == str(other.id)
    repeated = groups[1]
    assert repeated["count"] == 3
    assert repeated["active_count"] == 1
    assert repeated["severity"] == "high"
    assert _instant(repeated["first_detected_at"]) == _T0 - timedelta(minutes=10)
    assert _instant(repeated["last_seen_at"]) == _T0 + 4 * hour
    assert repeated["latest"]["id"] == str(newest.id)
    assert groups[2]["latest"]["id"] == str(zero.id)

    resolved = client.get(
        f"{_PLANTS}/{plant.id}/alert-groups",
        params={"status": "resolved"},
        headers=headers,
    ).json()
    assert resolved["total"] == 1
    assert resolved["items"][0]["count"] == 2
    assert resolved["items"][0]["severity"] == "high"

    paged = client.get(
        f"{_PLANTS}/{plant.id}/alert-groups",
        params={"limit": 1, "offset": 1},
        headers=headers,
    ).json()
    assert paged["total"] == 3
    assert [g["fingerprint"] for g in paged["items"]] == ["low_current"]
    assert paged["items"][0]["count"] == 3


def test_alert_groups_need_a_token_and_a_known_plant(
    client: TestClient, headers: dict[str, str]
) -> None:
    path = f"{_PLANTS}/{_MISSING}/alert-groups"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers).status_code == 404


# --- shelving ---------------------------------------------------------------


def test_shelve_is_role_gated_audited_and_filters_the_list(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
) -> None:
    operator_id = _add_user(application_session, "operator", ROLE_OPERATOR)
    _add_user(application_session, "viewer", ROLE_VIEWER)
    operator = _login(client, "operator")
    viewer = _login(client, "viewer")
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    alert = _alert(application_session, solar_string.id)
    other = _alert(
        application_session, solar_string.id, fingerprint="zero_current"
    )
    application_session.commit()
    path = f"{_ALERTS}/{alert.id}/shelve"

    assert client.post(path).status_code == 401
    denied = client.post(path, headers=viewer)
    assert denied.status_code == 403

    before = datetime.now(UTC)
    shelved = client.post(path, headers=operator)
    after = datetime.now(UTC)

    assert shelved.status_code == 200
    body = shelved.json()
    assert body["shelved"] is True
    assert body["status"] == "open"
    assert body["shelved_by"] == str(operator_id)
    until = _instant(body["shelved_until"])
    assert before + timedelta(hours=2) <= until <= after + timedelta(hours=2)
    audits = AuditRepository(application_session).list_by_resource(
        "alert", str(alert.id)
    )
    assert [row.action for row in audits] == ["alert.shelve"]
    assert audits[0].user_id == operator_id
    assert audits[0].context_json == {
        "status": "open",
        "hours": 2,
        "until": until.isoformat(),
    }

    alerts = f"{_PLANTS}/{plant.id}/alerts"
    hidden = client.get(alerts, params={"shelved": "false"}, headers=viewer).json()
    only = client.get(alerts, params={"shelved": "true"}, headers=viewer).json()
    everything = client.get(alerts, headers=viewer).json()
    assert [item["id"] for item in hidden["items"]] == [str(other.id)]
    assert hidden["total"] == 1
    assert [item["id"] for item in only["items"]] == [str(alert.id)]
    assert everything["total"] == 2

    detail = client.get(f"{_ALERTS}/{alert.id}", headers=viewer).json()
    assert detail["shelved"] is True

    unshelve = f"{_ALERTS}/{alert.id}/unshelve"
    assert client.post(unshelve, headers=viewer).status_code == 403
    released = client.post(unshelve, headers=operator)
    assert released.status_code == 200
    assert released.json()["shelved"] is False
    assert released.json()["shelved_until"] is None
    again = client.post(unshelve, headers=operator)
    assert again.status_code == 409
    application_session.expire_all()
    actions = [
        (row.action, row.context_json.get("reason"))
        for row in AuditRepository(application_session).list_by_resource(
            "alert", str(alert.id)
        )
    ]
    assert actions == [("alert.shelve", None), ("alert.unshelve", "manual")]


def test_shelving_a_resolved_or_unknown_alert_is_refused(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    resolved = _alert(
        application_session, asset_factory.string().id, status="resolved"
    )
    application_session.commit()

    refused = client.post(f"{_ALERTS}/{resolved.id}/shelve", headers=headers)
    unknown = client.post(f"{_ALERTS}/{_MISSING}/shelve", headers=headers)

    assert refused.status_code == 409
    assert unknown.status_code == 404
    assert AuditRepository(application_session).list_by_resource(
        "alert", str(resolved.id)
    ) == []


def test_shelf_runs_out_by_itself_and_expiry_is_audited(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    alert = _alert(application_session, solar_string.id)
    application_session.commit()
    service = AlertService(application_session)
    at = datetime.now(UTC) - timedelta(hours=3)
    service.shelve(alert.id, _CALLER, now=at)
    assert alert.shelved_until == at + timedelta(hours=2)

    # Past shelved_until: no longer shelved, before any sweep runs.
    assert is_shelved(alert) is False
    assert is_shelved(alert, at + timedelta(minutes=119)) is True
    listed = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"shelved": "false"},
        headers=headers,
    ).json()
    assert [item["id"] for item in listed["items"]] == [str(alert.id)]
    assert listed["items"][0]["shelved"] is False

    assert service.expire_shelves() == 1
    assert service.expire_shelves() == 0
    application_session.expire_all()
    stored = application_session.get(Alert, alert.id)
    assert stored is not None
    assert stored.shelved_until is None
    assert stored.shelved_by is None
    audits = AuditRepository(application_session).list_by_resource(
        "alert", str(alert.id)
    )
    assert [row.action for row in audits] == ["alert.shelve", "alert.unshelve"]
    assert audits[1].user_id is None
    assert audits[1].context_json["reason"] == "expired"


def test_resolving_clears_the_shelf(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    _add_user(application_session, MASTER_USERNAME, None)
    alert = _alert(application_session, asset_factory.string().id)
    application_session.commit()
    service = AlertService(application_session)
    service.shelve(alert.id, _CALLER)

    resolved = service.resolve(alert.id, _CALLER, "replaced connector")

    assert resolved.shelved_until is None
    assert is_shelved(resolved) is False


# --- digest -----------------------------------------------------------------


class _Channel:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.messages: list[NotificationMessage] = []

    def send(self, message: NotificationMessage) -> DeliveryResult:
        self.messages.append(message)
        if self.fail:
            return DeliveryResult(ok=False, error="mailbox unavailable")
        return DeliveryResult(ok=True, error=None)


def _configure(session: Session, *, mode: str, minimum: str = "low") -> None:
    repository = ConfigurationRepository(session)
    repository.upsert("notifications", "recipients", ["a@example.com", "b@example.com"])
    repository.upsert("notifications", "min_severity", minimum)
    repository.upsert("notifications", "delivery_mode", mode)
    session.commit()


def _digest_rows(session: Session) -> list[NotificationHistory]:
    return list(
        session.scalars(
            select(NotificationHistory)
            .where(NotificationHistory.kind == "digest")
            .order_by(NotificationHistory.recipient)
        ).all()
    )


def _digest_alerts(
    session: Session, asset_factory: AssetFactory
) -> tuple[str, str]:
    """Alerts around the 04:00-05:00 UTC window. Returns two string codes."""
    inverter = asset_factory.inverter()
    first = asset_factory.string(inverter)
    second = asset_factory.string(inverter)
    in_window = _T0 + timedelta(minutes=5)
    _alert(session, first.id, status="resolved", severity="high", confirmed_at=in_window)
    _alert(session, first.id, confirmed_at=in_window + timedelta(minutes=30))
    _alert(session, second.id, severity="high", confirmed_at=in_window + timedelta(minutes=40))
    # Below min_severity medium.
    _alert(session, second.id, fingerprint="high_current", severity="low", confirmed_at=in_window)
    # Outside the window.
    _alert(session, second.id, fingerprint="zero_current", confirmed_at=_T0 + timedelta(hours=1))
    _alert(session, second.id, fingerprint="zero_current", status="resolved", confirmed_at=_T0 - timedelta(seconds=1))
    shelved = _alert(session, second.id, fingerprint="flatline", confirmed_at=in_window)
    shelved.shelved_until = datetime.now(UTC) + timedelta(hours=1)
    session.commit()
    return first.code, second.code


def test_immediate_mode_sends_no_digest(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    _configure(application_session, mode="immediate")
    _digest_alerts(application_session, asset_factory)
    channel = _Channel()

    written = NotificationService(
        application_session, _app_settings(), channel
    ).send_digest(_T0 + timedelta(hours=1, minutes=1))

    assert written == 0
    assert channel.messages == []


def test_hourly_digest_groups_last_hour_once_per_recipient(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    _configure(application_session, mode="hourly_digest", minimum="medium")
    first, second = _digest_alerts(application_session, asset_factory)
    channel = _Channel()
    service = NotificationService(application_session, _app_settings(), channel)
    now = _T0 + timedelta(hours=1, minutes=1)

    assert service.send_digest(now) == 2
    assert service.send_digest(now) == 0

    assert [m.recipient for m in channel.messages] == ["a@example.com", "b@example.com"]
    message = channel.messages[0]
    assert message.subject == (
        "SolarAIM digest: 3 alert(s), 2026-10-20 04:00 to 05:00 UTC"
    )
    lines = [line for line in message.text_body.splitlines() if line.startswith("- ")]
    assert len(lines) == 2
    assert f"/{first} low_current x2 [high]" in lines[0]
    assert f"/{second} low_current [high]" in lines[1]
    assert "flatline" not in message.text_body
    assert "high_current" not in message.text_body
    assert "zero_current" not in message.text_body
    assert "http://localhost:5173/alerts/" in message.html_body
    rows = _digest_rows(application_session)
    assert [(r.recipient, r.status, r.attempts) for r in rows] == [
        ("a@example.com", "sent", 1),
        ("b@example.com", "sent", 1),
    ]
    assert rows[0].alert_id is None
    assert rows[0].window_start == _T0
    assert rows[0].window_end == _T0 + timedelta(hours=1)


def test_failed_digest_is_retried_by_the_shared_retry(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    _configure(application_session, mode="hourly_digest")
    _digest_alerts(application_session, asset_factory)
    failing = _Channel(fail=True)
    now = _T0 + timedelta(hours=1, minutes=1)

    NotificationService(application_session, _app_settings(), failing).send_digest(now)
    pending = _digest_rows(application_session)
    assert [(r.status, r.attempts, r.last_error) for r in pending] == [
        ("pending", 1, "mailbox unavailable"),
        ("pending", 1, "mailbox unavailable"),
    ]

    working = _Channel()
    NotificationService(application_session, _app_settings(), working).retry_pending()

    application_session.expire_all()
    rows = _digest_rows(application_session)
    assert [(r.status, r.attempts) for r in rows] == [("sent", 2), ("sent", 2)]
    assert len(working.messages) == 2
    assert working.messages[0].subject.startswith("SolarAIM digest: 4 alert(s)")


def test_digest_mode_holds_back_immediate_mail(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    _configure(application_session, mode="hourly_digest")
    solar_string = asset_factory.string()
    _alert(application_session, solar_string.id)
    application_session.commit()
    channel = _Channel()

    NotificationService(application_session, _app_settings(), channel).on_confirmed(
        ConfirmedAlertEvent(
            string_id=solar_string.id,
            fingerprint="low_current",
            severity="medium",
            cycle_id=uuid.uuid4(),
            first_detected_at=_T0,
            confirmed_at=_T0,
        )
    )

    assert channel.messages == []


def test_digest_routes(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    _configure(application_session, mode="immediate")
    off = client.post("/api/v1/operations/send-digest", headers=headers)
    assert off.status_code == 200
    assert off.json() == {"delivery_mode": "immediate", "written": 0}

    _configure(application_session, mode="hourly_digest")
    solar_string = asset_factory.string()
    last_hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    _alert(
        application_session,
        solar_string.id,
        confirmed_at=last_hour - timedelta(minutes=30),
    )
    application_session.commit()

    sent = client.post("/api/v1/operations/send-digest", headers=headers)
    assert sent.status_code == 200
    assert sent.json() == {"delivery_mode": "hourly_digest", "written": 2}

    listed = client.get("/api/v1/operations/digests", headers=headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["delivery_mode"] == "hourly_digest"
    assert [item["recipient"] for item in body["items"]] == [
        "a@example.com",
        "b@example.com",
    ]
    # SMTP is not configured in this app, so the first attempt stays pending.
    assert {item["status"] for item in body["items"]} == {"pending"}
    assert _instant(body["items"][0]["window_end"]) == last_hour
    assert client.get("/api/v1/operations/digests").status_code == 401
