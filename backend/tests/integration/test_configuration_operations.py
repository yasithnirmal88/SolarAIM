"""Configuration and operations routes."""

import os
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.application.configuration import SystemConfiguration
from app.models.application.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.scheduler.runner import INGESTION_JOB_ID
from app.services.auth.service import hash_password
from app.services.ingestion.normalization import default_inverter_status_map
from app.sources.base import SourceUnavailableError
from app.sources.fake.adapter import FakeSourceClient
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_CONFIGURATION = "/api/v1/configuration"
_OPERATIONS = "/api/v1/operations"
_CALLER = user_id(MASTER_USERNAME)
_WINDOW = "2026-09-28T07:30:00+00:00"

_DETECTION_KEYS = (
    "stale_tolerance_minutes",
    "environment_match_tolerance_minutes",
    "eval_min_irradiance_w_m2",
    "zero_current_a",
    "zero_current_sibling_min_a",
    "low_current_ratio",
    "high_current_ratio",
    "low_current_high_severity_ratio",
    "cycle_interval_minutes",
)
_BASELINE_KEYS = (
    "baseline_irradiance_bucket_w_m2",
    "baseline_min_samples",
    "baseline_min_irradiance_w_m2",
    "baseline_window_days",
    "baseline_rebuild_hour_local",
)
_INGESTION_KEYS = (
    "inverter_status_map",
    "max_string_current_a",
    "max_string_voltage_v",
)


def _app_settings() -> Settings:
    return get_settings().model_copy(update={"source_adapter": "fake"})


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings=_app_settings())) as test_client:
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


def _values(response_json: dict[str, object]) -> dict[str, object]:
    items = response_json["items"]
    assert isinstance(items, list)
    return {str(item["key"]): item["value"] for item in items}


def test_get_detection_returns_live_settings(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get(f"{_CONFIGURATION}/detection", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["category"] == "detection"
    values = _values(body)
    settings = client.app.state.settings
    assert tuple(values) == _DETECTION_KEYS
    for key in _DETECTION_KEYS:
        assert values[key] == getattr(settings, key)


def test_get_baseline_and_ingestion_return_live_values(
    client: TestClient, headers: dict[str, str]
) -> None:
    settings = client.app.state.settings
    baseline = client.get(f"{_CONFIGURATION}/baseline", headers=headers)
    ingestion = client.get(f"{_CONFIGURATION}/ingestion", headers=headers)

    assert baseline.status_code == 200
    assert ingestion.status_code == 200
    baseline_values = _values(baseline.json())
    ingestion_values = _values(ingestion.json())
    assert tuple(baseline_values) == _BASELINE_KEYS
    assert tuple(ingestion_values) == _INGESTION_KEYS
    for key in _BASELINE_KEYS:
        assert baseline_values[key] == getattr(settings, key)
    assert ingestion_values["inverter_status_map"] == default_inverter_status_map()
    assert ingestion_values["max_string_current_a"] == settings.max_string_current_a
    assert ingestion_values["max_string_voltage_v"] == settings.max_string_voltage_v


def test_put_low_current_ratio_persists_and_overlays(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
) -> None:
    updated = client.put(
        f"{_CONFIGURATION}/detection/low_current_ratio",
        headers=headers,
        json={"value": 0.75},
    )
    assert updated.status_code == 200
    assert updated.json() == {"key": "low_current_ratio", "value": 0.75}

    listed = client.get(f"{_CONFIGURATION}/detection", headers=headers)
    assert _values(listed.json())["low_current_ratio"] == 0.75
    assert client.app.state.settings.low_current_ratio == 0.75

    application_session.expire_all()
    row = application_session.scalar(
        select(SystemConfiguration).where(
            SystemConfiguration.category == "detection",
            SystemConfiguration.key == "low_current_ratio",
        )
    )
    assert row is not None
    assert row.value_json == 0.75
    records = AuditRepository(application_session).list_by_resource(
        "configuration", "detection/low_current_ratio"
    )
    assert len(records) == 1
    assert records[0].action == "configuration.update"
    assert records[0].user_id == _CALLER
    assert records[0].context_json == {
        "category": "detection",
        "key": "low_current_ratio",
        "from_value": 0.6,
        "to_value": 0.75,
    }

    password = os.environ["SEED_MASTER_PASSWORD"]
    with TestClient(create_app()) as restarted:
        login = restarted.post(
            "/api/v1/auth/login",
            json={"username": MASTER_USERNAME, "password": password},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        again = restarted.get(
            f"{_CONFIGURATION}/detection",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert again.status_code == 200
    assert _values(again.json())["low_current_ratio"] == 0.75
    assert restarted.app.state.settings.low_current_ratio == 0.75


def test_put_cycle_interval_reschedules_ingestion(
    application_session: Session,
) -> None:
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
    settings = _app_settings().model_copy(
        update={"scheduler_enabled": True, "cycle_interval_minutes": 10}
    )
    with TestClient(create_app(settings=settings)) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"username": MASTER_USERNAME, "password": password},
        )
        token = login.json()["access_token"]
        updated = client.put(
            f"{_CONFIGURATION}/detection/cycle_interval_minutes",
            headers={"Authorization": f"Bearer {token}"},
            json={"value": 5},
        )

        assert updated.status_code == 200
        job = client.app.state.scheduler.get_job(INGESTION_JOB_ID)
        assert job.trigger.interval == timedelta(minutes=5)


@pytest.mark.parametrize("key", ["jwt_secret", "api_token"])
def test_secret_like_keys_are_rejected(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    key: str,
) -> None:
    response = client.put(
        f"{_CONFIGURATION}/detection/{key}",
        headers=headers,
        json={"value": "nope"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    application_session.expire_all()
    stored = application_session.scalar(
        select(SystemConfiguration).where(SystemConfiguration.key == key)
    )
    assert stored is None


def test_invalid_configuration_value_is_rejected(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.put(
        f"{_CONFIGURATION}/detection/low_current_ratio",
        headers=headers,
        json={"value": 0},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert client.app.state.settings.low_current_ratio == 0.6


def test_rebuild_rejects_a_non_positive_window(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post(
        f"{_OPERATIONS}/rebuild-baselines",
        headers=headers,
        json={"window_days": 0},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_unknown_configuration_key_is_not_found(
    client: TestClient, headers: dict[str, str]
) -> None:
    missing_key = client.put(
        f"{_CONFIGURATION}/detection/not_a_setting",
        headers=headers,
        json={"value": 1},
    )
    missing_category = client.get(
        f"{_CONFIGURATION}/not-a-category", headers=headers
    )

    assert missing_key.status_code == 404
    assert missing_key.json()["error"]["code"] == "not_found"
    assert missing_category.status_code == 404
    assert missing_category.json()["error"]["code"] == "not_found"


def test_put_inverter_status_map_round_trips(
    client: TestClient, headers: dict[str, str]
) -> None:
    payload = {"grid connected": "producing", "fault": "fault"}
    updated = client.put(
        f"{_CONFIGURATION}/ingestion/inverter_status_map",
        headers=headers,
        json={"value": payload},
    )
    listed = client.get(f"{_CONFIGURATION}/ingestion", headers=headers)

    assert updated.status_code == 200
    assert updated.json()["value"] == payload
    assert _values(listed.json())["inverter_status_map"] == payload


def test_run_cycle_returns_ingestion_and_evaluation(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post(
        f"{_OPERATIONS}/run-cycle",
        headers=headers,
        json={"window_start": _WINDOW},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["readings_received"] == 12
    assert body["readings_stored"] == 12
    assert body["readings_rejected"] == 0
    assert body["error_summary"] is None
    assert body["window_start"].startswith("2026-09-28T07:30:00")
    evaluation = body["evaluation"]
    assert evaluation["status"] == "evaluated"
    assert evaluation["skip_reason"] is None
    assert (
        evaluation["normal"] + evaluation["abnormal"] + evaluation["ineligible"]
        == 3
    )


def test_failed_cycle_is_reported_in_the_body(
    client: TestClient,
    headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fetch_readings(
        self: FakeSourceClient, window_start: object, window_end: object
    ) -> None:
        raise SourceUnavailableError("down")

    monkeypatch.setattr(FakeSourceClient, "fetch_readings", fetch_readings)
    response = client.post(
        f"{_OPERATIONS}/run-cycle",
        headers=headers,
        json={"window_start": _WINDOW},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "failed"
    assert body["evaluation"] is None
    assert body["readings_received"] == 0
    assert body["readings_stored"] == 0
    assert body["error_summary"] == "fetch failed: SourceUnavailableError"


def test_rebuild_baselines_skips_inactive_plants(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    asset_factory: AssetFactory,
) -> None:
    active = asset_factory.plant(active=True, code="active-plant")
    asset_factory.plant(active=False, code="inactive-plant")
    application_session.commit()

    response = client.post(
        f"{_OPERATIONS}/rebuild-baselines",
        headers=headers,
        json={},
    )

    assert response.status_code == 200
    reports = response.json()["reports"]
    assert [report["plant_id"] for report in reports] == [str(active.id)]
    assert reports[0]["version"] is None
    assert reports[0]["samples_used"] == 0


def test_sync_assets_and_source_health(
    client: TestClient, headers: dict[str, str]
) -> None:
    synced = client.post(f"{_OPERATIONS}/sync-assets", headers=headers)
    health = client.get(f"{_OPERATIONS}/source-health", headers=headers)

    assert synced.status_code == 200
    assert synced.json() == {"created": 5, "updated": 0, "unchanged": 0}
    assert health.status_code == 200
    assert health.json()["ok"] is True
    assert health.json()["source_time"].startswith("2026-09-28T08:00:00")


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{_CONFIGURATION}/detection", None),
        (
            "put",
            f"{_CONFIGURATION}/detection/low_current_ratio",
            {"value": 0.75},
        ),
        ("post", f"{_OPERATIONS}/run-cycle", {"window_start": _WINDOW}),
        ("post", f"{_OPERATIONS}/rebuild-baselines", {}),
        ("post", f"{_OPERATIONS}/sync-assets", None),
        ("get", f"{_OPERATIONS}/source-health", None),
    ],
)
def test_new_routes_reject_a_missing_token(
    client: TestClient,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    kwargs: dict[str, object] = {}
    if body is not None:
        kwargs["json"] = body
    response = client.request(method, path, **kwargs)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_bad_token_is_unauthenticated(client: TestClient) -> None:
    response = client.get(
        f"{_CONFIGURATION}/detection",
        headers={"Authorization": "Bearer not-a-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"
