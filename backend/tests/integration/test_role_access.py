"""Viewer, Operator, and Administrator against the permission matrix."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import get_settings
from app.database.application import get_application_engine
from app.main import create_app
from app.models.application.audit import AuditRecord
from app.models.application.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.services.auth.roles import ROLE_ADMINISTRATOR, ROLE_OPERATOR, ROLE_VIEWER
from app.services.auth.service import decode_access_token, hash_password
from tests.accounts import assign_role

_LOGIN = "/api/v1/auth/login"
_ME = "/api/v1/auth/me"
_USERS = "/api/v1/users"
_PLANTS = "/api/v1/plants"
_MISSING = "00000000-0000-0000-0000-000000000099"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def test_token_role_survives_a_later_role_change(
    application_session: Session, client: TestClient
) -> None:
    password = os.environ["SEED_MASTER_PASSWORD"]
    _add_user(
        application_session,
        username=MASTER_USERNAME,
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    token = _login(client, MASTER_USERNAME, password)
    assert decode_access_token(token).role == ROLE_ADMINISTRATOR

    assign_role(application_session, user_id(MASTER_USERNAME), ROLE_VIEWER)
    application_session.commit()

    still_admin = client.get(_USERS, headers=_bearer(token))
    assert still_admin.status_code == 200

    viewer = _login(client, MASTER_USERNAME, password)
    assert decode_access_token(viewer).role == ROLE_VIEWER
    denied = client.get(_USERS, headers=_bearer(viewer))
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden"


def test_token_without_a_role_claim_is_forbidden(
    application_session: Session, client: TestClient
) -> None:
    password = os.environ["SEED_MASTER_PASSWORD"]
    user = _add_user(
        application_session,
        username=MASTER_USERNAME,
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    settings = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": now + timedelta(hours=1),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(_ME, headers=_bearer(token))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_viewer_cannot_write_and_operator_cannot_edit_configuration(
    application_session: Session, client: TestClient
) -> None:
    password = os.environ["SEED_MASTER_PASSWORD"]
    _add_user(
        application_session,
        username="viewer",
        password=password,
        role=ROLE_VIEWER,
        email="viewer@example.com",
    )
    _add_user(
        application_session,
        username="operator",
        password=password,
        role=ROLE_OPERATOR,
        email="operator@example.com",
    )
    viewer = _bearer(_login(client, "viewer", password))
    operator = _bearer(_login(client, "operator", password))

    assert client.get(_PLANTS, headers=viewer).status_code == 200
    acknowledge = client.post(
        f"/api/v1/alerts/{_MISSING}/acknowledge", headers=viewer
    )
    assert acknowledge.status_code == 403
    monitored = client.patch(
        f"/api/v1/strings/{_MISSING}",
        json={"monitored": False},
        headers=viewer,
    )
    assert monitored.status_code == 403
    assert client.post(
        _USERS,
        json={
            "username": "extra",
            "password": "temporary-password",
            "role": ROLE_VIEWER,
        },
        headers=viewer,
    ).status_code == 403

    assert client.get(_PLANTS, headers=operator).status_code == 200
    config = client.put(
        "/api/v1/configuration/detection/low_current_ratio",
        json={"value": 0.55},
        headers=operator,
    )
    assert config.status_code == 403
    cycle = client.post(
        "/api/v1/operations/run-cycle",
        json={"window_start": "2026-10-27T00:00:00+00:00"},
        headers=operator,
    )
    assert cycle.status_code == 403
    assert client.get(_USERS, headers=operator).status_code == 403
    assert client.post(
        "/api/v1/operations/test-notification", headers=operator
    ).status_code == 403


def test_admin_user_flows_audit_and_forced_password_change(
    application_session: Session, client: TestClient
) -> None:
    password = os.environ["SEED_MASTER_PASSWORD"]
    admin = _add_user(
        application_session,
        username=MASTER_USERNAME,
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    admin_headers = _bearer(_login(client, MASTER_USERNAME, password))
    me = client.get(_ME, headers=admin_headers)
    assert me.status_code == 200
    assert me.json()["role"] == ROLE_ADMINISTRATOR
    assert "manage_users" in me.json()["permissions"]

    created = client.post(
        _USERS,
        json={
            "username": "plant-op",
            "password": "temporary-password",
            "email": "plant-op@example.com",
            "role": ROLE_OPERATOR,
            "receive_alert_emails": True,
        },
        headers=admin_headers,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["role"] == ROLE_OPERATOR
    assert body["must_change_password"] is True
    assert body["receive_alert_emails"] is True
    operator_id = body["id"]

    listed = client.get(_USERS, headers=admin_headers)
    assert listed.status_code == 200
    assert {row["username"] for row in listed.json()} >= {
        MASTER_USERNAME,
        "plant-op",
    }

    updated = client.patch(
        f"{_USERS}/{operator_id}",
        json={"role": ROLE_VIEWER, "active": False},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["role"] == ROLE_VIEWER
    assert updated.json()["active"] is False

    reset = client.post(
        f"{_USERS}/{operator_id}/reset-password",
        json={"password": "another-temporary"},
        headers=admin_headers,
    )
    assert reset.status_code == 204

    application_session.expire_all()
    create_audit = _audits(application_session, operator_id, "user.create")
    assert create_audit[0].user_id == admin.id
    assert "temporary-password" not in str(create_audit[0].context_json)
    update_audit = _audits(application_session, operator_id, "user.update")
    assert update_audit[0].context_json["role"] == {
        "from": ROLE_OPERATOR,
        "to": ROLE_VIEWER,
    }
    reset_audit = _audits(application_session, operator_id, "user.reset_password")
    assert reset_audit[0].context_json == {}

    client.patch(
        f"{_USERS}/{operator_id}",
        json={"active": True},
        headers=admin_headers,
    )
    forced = _bearer(_login(client, "plant-op", "another-temporary"))
    blocked = client.get(_PLANTS, headers=forced)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["message"] == "password_change_required"
    changed = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "another-temporary",
            "new_password": "chosen-password",
        },
        headers=forced,
    )
    assert changed.status_code == 204
    again = _bearer(_login(client, "plant-op", "chosen-password"))
    assert client.get(_PLANTS, headers=again).status_code == 200
    me_after = client.get(_ME, headers=again)
    assert me_after.json()["must_change_password"] is False
    assert me_after.json()["role"] == ROLE_VIEWER


def test_admin_cannot_lock_themselves_out(
    application_session: Session, client: TestClient
) -> None:
    """Regression: master switched off their own Active flag on the Users page.

    The token stayed valid, so every later request answered 403 forbidden
    and the dashboard toasted it on every poll.
    """
    password = os.environ["SEED_MASTER_PASSWORD"]
    admin = _add_user(
        application_session,
        username=MASTER_USERNAME,
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    headers = _bearer(_login(client, MASTER_USERNAME, password))

    opted_in = client.patch(
        f"{_USERS}/{admin.id}",
        json={"receive_alert_emails": True},
        headers=headers,
    )
    assert opted_in.status_code == 200
    assert opted_in.json()["receive_alert_emails"] is True
    assert opted_in.json()["active"] is True

    deactivated = client.patch(
        f"{_USERS}/{admin.id}", json={"active": False}, headers=headers
    )
    assert deactivated.status_code == 400
    assert deactivated.json()["error"]["message"] == (
        "you cannot deactivate your own account"
    )
    demoted = client.patch(
        f"{_USERS}/{admin.id}", json={"role": ROLE_VIEWER}, headers=headers
    )
    assert demoted.status_code == 400
    assert "Administrator role" in demoted.json()["error"]["message"]

    application_session.expire_all()
    stored = application_session.get(User, admin.id)
    assert stored is not None and stored.active is True
    assert client.get(_PLANTS, headers=headers).status_code == 200


def test_last_active_administrator_is_kept(
    application_session: Session, client: TestClient
) -> None:
    password = os.environ["SEED_MASTER_PASSWORD"]
    _add_user(
        application_session,
        username=MASTER_USERNAME,
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    other = _add_user(
        application_session,
        username="second-admin",
        password=password,
        role=ROLE_ADMINISTRATOR,
    )
    headers = _bearer(_login(client, MASTER_USERNAME, password))

    demoted = client.patch(
        f"{_USERS}/{other.id}", json={"role": ROLE_OPERATOR}, headers=headers
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == ROLE_OPERATOR

    assign_role(application_session, user_id(MASTER_USERNAME), ROLE_VIEWER)
    assign_role(application_session, other.id, ROLE_ADMINISTRATOR)
    application_session.commit()
    second_headers = _bearer(_login(client, "second-admin", password))
    master_id = user_id(MASTER_USERNAME)
    assign_role(application_session, master_id, ROLE_ADMINISTRATOR)
    assign_role(application_session, other.id, ROLE_OPERATOR)
    application_session.commit()
    # second-admin still holds an Administrator token; master is the only
    # active Administrator in the store, so deactivating master is refused.
    refused = client.patch(
        f"{_USERS}/{master_id}", json={"active": False}, headers=second_headers
    )
    assert refused.status_code == 400
    assert refused.json()["error"]["message"] == (
        "at least one active Administrator is required"
    )


def test_upgrade_assigns_administrator_to_an_existing_user(
    application_alembic_config: Config,
    application_database: None,
) -> None:
    del application_database
    engine = get_application_engine()
    engine.dispose()
    legacy_id = uuid.uuid4()
    command.downgrade(application_alembic_config, "0004")
    try:
        with engine.connect() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (id, username, password_hash, active) "
                    "VALUES (:id, :username, :password_hash, true)"
                ),
                {
                    "id": legacy_id,
                    "username": "legacy-user",
                    "password_hash": "hash",
                },
            )
            connection.commit()
        command.upgrade(application_alembic_config, "head")
        with engine.connect() as connection:
            role = connection.execute(
                text(
                    "SELECT roles.name FROM user_roles "
                    "JOIN roles ON roles.id = user_roles.role_id "
                    "WHERE user_roles.user_id = :id"
                ),
                {"id": legacy_id},
            ).scalar_one()
        assert role == ROLE_ADMINISTRATOR
    finally:
        engine.dispose()
        command.upgrade(application_alembic_config, "head")


def _add_user(
    session: Session,
    *,
    username: str,
    password: str,
    role: str,
    email: str | None = None,
) -> User:
    user = UserRepository(session).add(
        User(
            id=user_id(username),
            username=username,
            email=email,
            password_hash=hash_password(password),
            active=True,
        )
    )
    assign_role(session, user.id, role)
    session.commit()
    session.refresh(user)
    return user


def _login(client: TestClient, username: str, password: str) -> str:
    response = client.post(
        _LOGIN, json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    assert isinstance(token, str)
    return token


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _audits(
    session: Session, user_id_value: str, action: str
) -> list[AuditRecord]:
    return [
        row
        for row in AuditRepository(session).list_by_resource("user", user_id_value)
        if row.action == action
    ]
