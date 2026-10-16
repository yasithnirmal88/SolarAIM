import logging
import re
import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.core.logging import configure_logging
from app.main import create_app

_USER_ID = "11111111-1111-1111-1111-111111111111"
_LEAK = "marker-do-not-leak"


def _error(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def _build_probe_app() -> FastAPI:
    app = create_app()

    @app.get("/_test/not-found", include_in_schema=False)
    def _not_found() -> None:
        raise NotFoundError("plant is missing")

    @app.get("/_test/transition", include_in_schema=False)
    def _transition() -> None:
        raise InvalidTransitionError("cannot acknowledge")

    @app.get("/_test/invalid", include_in_schema=False)
    def _invalid() -> None:
        raise ValidationError("note is blank")

    class _Body(BaseModel):
        name: str
        password: str

    @app.post("/_test/validate", include_in_schema=False)
    def _validate(body: _Body) -> dict[str, str]:
        return {"name": body.name}

    @app.get("/_test/unauthenticated", include_in_schema=False)
    def _unauthenticated() -> None:
        raise HTTPException(status_code=401, detail="unauthenticated")

    @app.get("/_test/forbidden", include_in_schema=False)
    def _forbidden() -> None:
        raise HTTPException(status_code=403, detail="forbidden")

    @app.get("/_test/http-500", include_in_schema=False)
    def _http_500() -> None:
        raise HTTPException(status_code=500, detail=_LEAK)

    @app.get("/_test/boom", include_in_schema=False)
    def _boom() -> None:
        raise RuntimeError(_LEAK)

    @app.get("/_test/boom-secret", include_in_schema=False)
    def _boom_secret() -> None:
        secret = get_settings().jwt_secret.get_secret_value()
        raise RuntimeError(secret)

    @app.get("/_test/as-user", include_in_schema=False)
    def _as_user(request: Request) -> dict[str, bool]:
        request.state.user_id = _USER_ID
        return {"ok": True}

    @app.post("/_test/empty", status_code=204, include_in_schema=False)
    def _empty() -> None:
        return None

    return app


@pytest.fixture
def probe_app() -> FastAPI:
    return _build_probe_app()


@pytest.fixture
def client(probe_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(probe_app) as test_client:
        yield test_client


def _http_messages(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(
        record.getMessage()
        for record in caplog.records
        if record.name == "solaraim.http"
    )


def _is_uuid(value: str) -> bool:
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == value


def test_not_found_uses_the_envelope(client: TestClient) -> None:
    response = client.get(
        "/_test/not-found", headers={"X-Request-ID": "trace-not-found"}
    )

    assert response.status_code == 404
    assert response.json() == _error("not_found", "plant is missing")
    assert response.headers["x-request-id"] == "trace-not-found"


def test_invalid_transition_uses_the_envelope(client: TestClient) -> None:
    response = client.get("/_test/transition")

    assert response.status_code == 409
    assert response.json() == _error("invalid_transition", "cannot acknowledge")


def test_domain_validation_uses_the_envelope(client: TestClient) -> None:
    response = client.get("/_test/invalid")

    assert response.status_code == 400
    assert response.json() == _error("validation_error", "note is blank")


def test_request_validation_is_400_without_the_input(
    client: TestClient,
) -> None:
    response = client.post(
        "/_test/validate",
        json={"password": "super-secret-password"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "validation error"
    errors = body["error"]["details"]["errors"]
    assert errors
    assert all(set(error) == {"loc", "msg", "type"} for error in errors)
    assert "super-secret-password" not in response.text


def test_missing_token_is_unauthenticated(client: TestClient) -> None:
    response = client.get("/_test/unauthenticated")

    assert response.status_code == 401
    assert response.json() == _error("unauthenticated", "unauthenticated")


def test_inactive_user_style_forbidden(client: TestClient) -> None:
    response = client.get("/_test/forbidden")

    assert response.status_code == 403
    assert response.json() == _error("forbidden", "forbidden")


def test_unknown_route_is_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/missing")

    assert response.status_code == 404
    assert response.json() == _error("not_found", "Not Found")


def test_unhandled_error_hides_the_traceback(
    probe_app: FastAPI,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="solaraim.http"):
        with TestClient(probe_app, raise_server_exceptions=False) as test_client:
            response = test_client.get(
                "/_test/boom", headers={"X-Request-ID": "err-trace-1"}
            )

    assert response.status_code == 500
    assert response.headers["x-request-id"] == "err-trace-1"
    assert response.json() == {
        "error": {
            "code": "internal",
            "message": "internal error",
            "details": {"correlation_id": "err-trace-1"},
        }
    }
    assert _LEAK not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text
    logged = caplog.text
    assert "err-trace-1" in logged
    assert "Traceback" in logged
    assert _LEAK in logged


def test_http_500_does_not_echo_the_detail(
    probe_app: FastAPI,
) -> None:
    with TestClient(probe_app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/_test/http-500")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal"
    assert body["error"]["message"] == "internal error"
    assert set(body["error"]["details"]) == {"correlation_id"}
    assert body["error"]["details"]["correlation_id"] == response.headers[
        "x-request-id"
    ]
    assert _LEAK not in response.text


def test_unhandled_error_redacts_secrets_in_the_log(
    probe_app: FastAPI,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = get_settings().jwt_secret.get_secret_value()
    configure_logging(get_settings())
    with TestClient(probe_app, raise_server_exceptions=False) as test_client:
        response = test_client.get(
            "/_test/boom-secret", headers={"X-Request-ID": "err-secret-1"}
        )

    captured = capsys.readouterr()
    rendered = captured.out + captured.err
    assert response.status_code == 500
    assert secret not in response.text
    assert secret not in rendered
    assert "err-secret-1" in rendered
    assert "***" in rendered


def test_request_id_round_trips(client: TestClient) -> None:
    response = client.get(
        "/health/live", headers={"X-Request-ID": "trace-health-1"}
    )

    assert response.status_code == 200
    assert response.json() == {"status": "live"}
    assert response.headers["x-request-id"] == "trace-health-1"


def test_missing_request_id_is_a_uuid(client: TestClient) -> None:
    response = client.get("/health/live")

    assert _is_uuid(response.headers["x-request-id"])


@pytest.mark.parametrize(
    "header",
    ["", "   ", "not a token", "x" * 129, "bad\nid"],
)
def test_invalid_request_id_is_replaced(client: TestClient, header: str) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": header})

    request_id = response.headers["x-request-id"]
    assert request_id != header
    assert _is_uuid(request_id)


def test_health_ready_stays_outside_the_envelope() -> None:
    app = create_app(
        application_store_check=lambda: False,
        telemetry_store_check=lambda: True,
    )
    with TestClient(app) as test_client:
        response = test_client.get(
            "/health/ready", headers={"X-Request-ID": "ready-trace-1"}
        )

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "application": "down",
        "telemetry": "up",
    }
    assert "error" not in response.json()
    assert response.headers["x-request-id"] == "ready-trace-1"


def test_request_log_records_method_path_status_and_anonymous_user(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="solaraim.http"):
        response = client.get(
            "/health/live",
            params={"password": "query-secret-value"},
            headers={"Authorization": "Bearer bearer-secret-value"},
        )

    assert response.status_code == 200
    logged = _http_messages(caplog)
    assert "method=GET" in logged
    assert "path=/health/live" in logged
    assert "status=200" in logged
    assert re.search(r"duration_ms=\d+\.\d", logged)
    assert "user_id=-" in logged
    assert "query-secret-value" not in logged
    assert "bearer-secret-value" not in logged


def test_request_log_records_the_user_id(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="solaraim.http"):
        response = client.get("/_test/as-user")

    assert response.status_code == 200
    logged = _http_messages(caplog)
    assert "path=/_test/as-user" in logged
    assert f"user_id={_USER_ID}" in logged
    assert "status=200" in logged


def test_empty_response_keeps_an_empty_body(client: TestClient) -> None:
    response = client.post(
        "/_test/empty", headers={"X-Request-ID": "trace-empty-1"}
    )

    assert response.status_code == 204
    assert response.content == b""
    assert response.headers["x-request-id"] == "trace-empty-1"
