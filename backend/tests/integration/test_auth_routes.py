import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.main import create_app
from app.models.application.audit import AuditRecord
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password, issue_token
from tests.accounts import assign_role

_LOGIN = "/api/v1/auth/login"
_ME = "/api/v1/auth/me"
_LOGOUT = "/api/v1/auth/logout"


@pytest.fixture(scope="module")
def master_password() -> str:
    return os.environ["SEED_MASTER_PASSWORD"]


@pytest.fixture(scope="module")
def master_password_hash(master_password: str) -> str:
    return hash_password(master_password)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _add_master(
    session: Session, password_hash: str, *, active: bool = True
) -> User:
    user = User(
        id=user_id(MASTER_USERNAME),
        username=MASTER_USERNAME,
        email=None,
        password_hash=password_hash,
        active=active,
    )
    UserRepository(session).add(user)
    assign_role(session, user.id)
    session.commit()
    session.refresh(user)
    return user


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _error(code: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": code}}


def test_login_as_seeded_master(
    application_session: Session,
    client: TestClient,
    master_password: str,
    master_password_hash: str,
) -> None:
    _add_master(application_session, master_password_hash)

    response = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": master_password},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"].count(".") == 2
    assert "expires_at" in body
    datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))


def test_wrong_password_is_unauthenticated(
    application_session: Session,
    client: TestClient,
    master_password_hash: str,
) -> None:
    _add_master(application_session, master_password_hash)

    response = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": "not-the-password"},
    )

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated")


def test_unknown_user_is_unauthenticated(client: TestClient) -> None:
    response = client.post(
        _LOGIN,
        json={"username": "nobody", "password": "any-password"},
    )

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated")


def test_expired_token_is_unauthenticated(
    application_session: Session,
    client: TestClient,
    master_password_hash: str,
) -> None:
    user = _add_master(application_session, master_password_hash)
    token, _ = issue_token(
        user, datetime.now(UTC) - timedelta(minutes=721), "Administrator"
    )

    response = client.get(_ME, headers=_bearer(token))

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated")


def test_truncated_token_is_unauthenticated(
    application_session: Session,
    client: TestClient,
    master_password: str,
    master_password_hash: str,
) -> None:
    _add_master(application_session, master_password_hash)
    login = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": master_password},
    )
    token = login.json()["access_token"]

    response = client.get(_ME, headers=_bearer(token[:-4]))

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated")


def test_inactive_user_is_forbidden(
    application_session: Session,
    client: TestClient,
    master_password: str,
    master_password_hash: str,
) -> None:
    _add_master(application_session, master_password_hash, active=False)

    response = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": master_password},
    )

    assert response.status_code == 403
    assert response.json() == _error("forbidden")


def test_me_returns_the_current_user(
    application_session: Session,
    client: TestClient,
    master_password: str,
    master_password_hash: str,
) -> None:
    user = _add_master(application_session, master_password_hash)
    login = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": master_password},
    )

    response = client.get(_ME, headers=_bearer(login.json()["access_token"]))

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "username": MASTER_USERNAME,
        "email": None,
        "active": True,
        "role": "Administrator",
        "permissions": [
            "view",
            "acknowledge_alerts",
            "resolve_alerts",
            "manage_maintenance",
            "toggle_monitored",
            "edit_configuration",
            "run_operations",
            "manage_users",
        ],
        "must_change_password": False,
    }


def test_logout_returns_204(
    application_session: Session,
    client: TestClient,
    master_password: str,
    master_password_hash: str,
) -> None:
    _add_master(application_session, master_password_hash)
    login = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": master_password},
    )

    response = client.post(
        _LOGOUT, headers=_bearer(login.json()["access_token"])
    )

    assert response.status_code == 204
    assert response.content == b""


def test_me_without_token_is_unauthenticated(client: TestClient) -> None:
    response = client.get(_ME)

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated")


def test_failed_login_writes_an_audit_row_without_the_password(
    application_session: Session,
    client: TestClient,
    master_password_hash: str,
) -> None:
    password = "not-the-password"
    _add_master(application_session, master_password_hash)

    response = client.post(
        _LOGIN,
        json={"username": MASTER_USERNAME, "password": password},
    )
    assert response.status_code == 401

    rows = list(
        application_session.scalars(
            select(AuditRecord).where(AuditRecord.action == "auth.login_failed")
        )
    )
    assert len(rows) == 1
    record = rows[0]
    assert record.resource_type == "user"
    assert record.resource_id == MASTER_USERNAME
    context = record.context_json or {}
    assert "password" not in context
    assert password not in json.dumps(context)
