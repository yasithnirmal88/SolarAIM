"""CORS preflight and the generated OpenAPI document."""

import os
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

_ALLOWED_ORIGIN = "http://localhost:5173"
_DISALLOWED_ORIGIN = "https://evil.example"
_LOGIN = "/api/v1/auth/login"

# Paths and methods from the Phase 6 endpoint table.
_PHASE_OPERATIONS = {
    ("/api/v1/auth/login", "post"),
    ("/api/v1/auth/me", "get"),
    ("/api/v1/plants", "get"),
    ("/api/v1/plants/{plant_id}", "get"),
    ("/api/v1/plants/{plant_id}/inverters", "get"),
    ("/api/v1/inverters/{inverter_id}", "get"),
    ("/api/v1/inverters/{inverter_id}/strings", "get"),
    ("/api/v1/strings/{string_id}", "get"),
    ("/api/v1/strings/{string_id}", "patch"),
    ("/api/v1/strings/{string_id}/readings", "get"),
    ("/api/v1/plants/{plant_id}/environment", "get"),
    ("/api/v1/plants/{plant_id}/latest", "get"),
    ("/api/v1/plants/{plant_id}/plant-reading", "get"),
    ("/api/v1/plants/{plant_id}/cycles", "get"),
    ("/api/v1/cycles/{cycle_id}", "get"),
    ("/api/v1/plants/{plant_id}/flags", "get"),
    ("/api/v1/strings/{string_id}/evaluations", "get"),
    ("/api/v1/cycles/{cycle_id}/evaluations", "get"),
    ("/api/v1/strings/{string_id}/baselines", "get"),
    ("/api/v1/plants/{plant_id}/alerts", "get"),
    ("/api/v1/alerts/{alert_id}", "get"),
    ("/api/v1/alerts/{alert_id}/notifications", "get"),
    ("/api/v1/alerts/{alert_id}/acknowledge", "post"),
    ("/api/v1/alerts/{alert_id}/resolve", "post"),
    ("/api/v1/plants/{plant_id}/maintenance", "get"),
    ("/api/v1/maintenance", "post"),
    ("/api/v1/maintenance/{task_id}", "get"),
    ("/api/v1/maintenance/{task_id}/start", "post"),
    ("/api/v1/maintenance/{task_id}/complete", "post"),
    ("/api/v1/configuration/{category}", "get"),
    ("/api/v1/configuration/{category}/{key}", "put"),
    ("/api/v1/operations/run-cycle", "post"),
    ("/api/v1/operations/rebuild-baselines", "post"),
    ("/api/v1/operations/sync-assets", "post"),
    ("/api/v1/operations/source-health", "get"),
    ("/api/v1/operations/test-notification", "post"),
}


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        application_database_url=os.environ["APPLICATION_DATABASE_URL"],
        telemetry_database_url=os.environ["TELEMETRY_DATABASE_URL"],
        jwt_secret=os.environ.get("JWT_SECRET", "test-jwt-secret"),
        scheduler_enabled=False,
        cors_origins="http://localhost:5173,http://127.0.0.1:5173",
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings=_settings())) as test_client:
        yield test_client


def _preflight(client: TestClient, origin: str) -> httpx.Response:
    return client.options(
        _LOGIN,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def test_preflight_allows_the_frontend_origin(client: TestClient) -> None:
    response = _preflight(client, _ALLOWED_ORIGIN)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == _ALLOWED_ORIGIN
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers
    assert response.headers.get("access-control-allow-credentials") is None


def test_preflight_does_not_reflect_a_disallowed_origin(
    client: TestClient,
) -> None:
    response = _preflight(client, _DISALLOWED_ORIGIN)

    assert response.headers.get("access-control-allow-origin") != (
        _DISALLOWED_ORIGIN
    )


def test_openapi_contains_the_phase_paths() -> None:
    document = create_app(settings=_settings()).openapi()
    paths = document["paths"]

    for path, method in _PHASE_OPERATIONS:
        operation = paths[path][method]
        assert operation["summary"]
        assert operation["description"]

    auth = next(tag for tag in document["tags"] if tag["name"] == "auth")
    description = auth["description"]
    assert "Example login" in description
    assert "/api/v1/auth/login" in description
    assert '"username": "master"' in description


def test_docs_returns_200(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200
