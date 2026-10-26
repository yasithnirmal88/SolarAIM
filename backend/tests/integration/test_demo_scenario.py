"""Test-only demo scenario route."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from tests.accounts import assign_role

_PATH = "/api/v1/operations/demo-scenario"
_CALLER = user_id(MASTER_USERNAME)


def _settings(app_env: str) -> Settings:
    return get_settings().model_copy(
        update={
            "app_env": app_env,
            "source_adapter": "fake",
            "scheduler_enabled": False,
            "cycle_interval_minutes": 10,
        }
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings=_settings("test"))) as test_client:
        yield test_client


@pytest.fixture
def headers(application_session: Session, client: TestClient) -> dict[str, str]:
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
    response = client.post(
        "/api/v1/auth/login",
        json={"username": MASTER_USERNAME, "password": password},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_demo_scenario_requires_a_token(client: TestClient) -> None:
    response = client.post(_PATH)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_demo_scenario_returns_a_flag_and_one_alert(
    client: TestClient, headers: dict[str, str]
) -> None:
    first = client.post(_PATH, headers=headers)
    assert first.status_code == 200
    body = first.json()
    plant_id = body["plant_id"]
    flag_string_id = body["flag_string_id"]
    alert_id = body["alert_id"]
    toggle_string_id = body["toggle_string_id"]
    assert len({plant_id, flag_string_id, alert_id, toggle_string_id}) == 4

    flags = client.get(f"/api/v1/plants/{plant_id}/flags", headers=headers)
    alerts = client.get(f"/api/v1/plants/{plant_id}/alerts", headers=headers)
    alert = client.get(f"/api/v1/alerts/{alert_id}", headers=headers)
    toggle = client.get(f"/api/v1/strings/{toggle_string_id}", headers=headers)

    assert flags.status_code == 200
    assert flags.json()["total"] == 1
    flag = flags.json()["items"][0]
    assert flag["string_id"] == flag_string_id
    assert flag["fingerprint"] == "low_current"
    assert flag["consecutive_count"] == 1

    assert alerts.status_code == 200
    assert alerts.json()["total"] == 1
    assert alerts.json()["items"][0]["id"] == alert_id
    assert alerts.json()["items"][0]["fingerprint"] == "low_current"
    assert alerts.json()["items"][0]["status"] == "open"

    assert alert.status_code == 200
    alert_body = alert.json()
    assert alert_body["id"] == alert_id
    assert alert_body["string_id"] not in {flag_string_id, toggle_string_id}
    assert alert_body["status"] == "open"
    assert alert_body["fingerprint"] == "low_current"

    assert toggle.status_code == 200
    assert toggle.json()["monitored"] is True
    assert toggle.json()["id"] == toggle_string_id

    second = client.post(_PATH, headers=headers)
    assert second.status_code == 200
    assert second.json() == body

    again = client.get(f"/api/v1/plants/{plant_id}/alerts", headers=headers)
    assert again.status_code == 200
    assert again.json()["total"] == 1
    assert again.json()["items"][0]["id"] == alert_id

    flags_again = client.get(f"/api/v1/plants/{plant_id}/flags", headers=headers)
    assert flags_again.status_code == 200
    assert flags_again.json()["total"] == 1
    assert flags_again.json()["items"][0]["string_id"] == flag_string_id


def test_development_env_does_not_register_demo_scenario() -> None:
    app = create_app(settings=_settings("development"))

    assert _PATH not in app.openapi()["paths"]
    with TestClient(app) as client:
        response = client.post(_PATH)

    assert response.status_code == 404


def test_committed_openapi_omits_demo_scenario() -> None:
    document = (
        Path(__file__).resolve().parents[3] / "docs" / "openapi.json"
    ).read_text(encoding="utf-8")

    assert "demo-scenario" not in document
