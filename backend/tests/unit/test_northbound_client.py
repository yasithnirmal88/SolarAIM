import json
import logging
import socket
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.sources.base import SourceContractError, SourceUnavailableError
from app.sources.northbound import NorthboundClient

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "northbound"
_USER_NAME = "nb-user-example"
_SYSTEM_CODE = "nb-system-code-example"
_DOCUMENTED_LOGIN_BODY = {
    "data": None,
    "success": True,
    "failCode": 0,
    "params": {},
    "message": (
        "Northbound API Reference: "
        "https://info.support.huawei.com/******/#/u?i=UsWJrsyw&l=en_US"
    ),
}


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 10, 23, 16, 30, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, *, minutes: int) -> None:
        self.now += timedelta(minutes=minutes)


def _load(name: str) -> dict[str, object]:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def _login_fixture(count: int) -> str:
    if count == 0:
        return "login-success.json"
    return "login-refresh.json"


def _response(name: str) -> httpx.Response:
    recorded = _load(name)
    headers = recorded["headers"]
    body = recorded["body"]
    assert isinstance(headers, dict)
    assert isinstance(body, dict)
    return httpx.Response(200, headers=headers, json=body)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
        "source_adapter": "northbound",
        "northbound_base_url": "https://nbi.example.test",
        "northbound_user_name": _USER_NAME,
        "northbound_system_code": _SYSTEM_CODE,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _open(
    handler: Callable[[httpx.Request], httpx.Response],
    clock: _Clock | None = None,
    sleeps: list[float] | None = None,
    **overrides: object,
) -> NorthboundClient:
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)

    def _sleep(delay: float) -> None:
        if sleeps is not None:
            sleeps.append(delay)

    return NorthboundClient(
        _settings(**overrides),
        client=http,
        now=clock or _Clock(),
        sleep=_sleep,
    )


def _secrets(*tokens: str) -> list[str]:
    return [_USER_NAME, _SYSTEM_CODE, *tokens]


def _redacted_snapshot(
    requests: list[httpx.Request], secrets: list[str]
) -> str:
    rows = []
    for request in requests:
        rows.append(
            {
                "path": request.url.path,
                "headers": dict(request.headers.items()),
                "body": request.content.decode("utf-8"),
            }
        )
    rendered = json.dumps(rows, sort_keys=True)
    for secret in sorted(secrets, key=len, reverse=True):
        rendered = rendered.replace(secret, "***")
    return rendered


def _assert_no_secrets(
    caplog: pytest.LogCaptureFixture,
    requests: list[httpx.Request],
    secrets: list[str],
) -> None:
    snapshot = _redacted_snapshot(requests, secrets)
    urls = " ".join(str(request.url) for request in requests)
    for secret in secrets:
        assert secret not in caplog.text
        assert secret not in snapshot
        assert secret not in urls
    assert "Bearer" not in snapshot
    assert "/thirdData/login" in caplog.text


@pytest.fixture(autouse=True)
def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*_args: object, **_kwargs: object) -> socket.socket:
        raise AssertionError("northbound tests must not open a socket")

    monkeypatch.setattr(socket, "create_connection", _blocked)


def test_login_fixtures_are_documentation_examples() -> None:
    success = _load("login-success.json")
    refresh = _load("login-refresh.json")
    missing = _load("login-missing-token.json")
    offline = _load("failcode-305.json")

    assert success["body"] == _DOCUMENTED_LOGIN_BODY
    assert refresh["body"] == _DOCUMENTED_LOGIN_BODY
    assert missing["body"] == _DOCUMENTED_LOGIN_BODY
    assert success["headers"] == {"XSRF-TOKEN": "nb-token-example-one"}
    assert refresh["headers"] == {"XSRF-TOKEN": "nb-token-example-two"}
    assert missing["headers"] == {}
    assert offline["body"]["failCode"] == 305
    assert offline["body"]["success"] is False
    assert offline["headers"] == {}
    rendered = json.dumps([success, refresh, missing, offline])
    assert "userName" not in rendered
    assert "systemCode" not in rendered
    assert _USER_NAME not in rendered
    assert _SYSTEM_CODE not in rendered


def test_fixture_token_is_attached_and_the_refresh_fixture_replaces_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = _Clock()
    seen: list[httpx.Request] = []
    logins = {"count": 0}
    first = _load("login-success.json")["headers"]["XSRF-TOKEN"]
    second = _load("login-refresh.json")["headers"]["XSRF-TOKEN"]
    assert isinstance(first, str)
    assert isinstance(second, str)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "nbi.example.test"
        assert "huawei" not in request.url.host
        seen.append(request)
        if request.url.path == "/thirdData/login":
            name = _login_fixture(logins["count"])
            logins["count"] += 1
            return _response(name)
        assert request.url.path == "/thirdData/stations"
        return _response("data-ok.json")

    caplog.set_level(logging.DEBUG)
    client = _open(handler, clock)
    try:
        client.post_json("/thirdData/stations", {"pageNo": 1})
        clock.advance(minutes=29)
        client.post_json("/thirdData/stations", {"pageNo": 1})
        clock.advance(minutes=30)
        client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert [request.url.path for request in seen] == [
        "/thirdData/login",
        "/thirdData/stations",
        "/thirdData/stations",
        "/thirdData/login",
        "/thirdData/stations",
    ]
    login, first_call, reused, refresh, replaced = seen
    assert json.loads(login.content) == {
        "userName": _USER_NAME,
        "systemCode": _SYSTEM_CODE,
    }
    assert login.headers["content-type"] == "application/json"
    assert "xsrf-token" not in login.headers
    assert "authorization" not in login.headers
    for request in (first_call, reused):
        assert request.headers["xsrf-token"] == first
        assert request.headers["content-type"] == "application/json"
        assert request.headers["accept"] == "application/json, */*"
        assert "authorization" not in request.headers
    assert "xsrf-token" not in refresh.headers
    assert replaced.headers["xsrf-token"] == second
    assert logins["count"] == 2
    assert "logout" not in {request.url.path for request in seen}
    secrets = _secrets(first, second)
    _assert_no_secrets(caplog, seen, secrets)
    snapshot = _redacted_snapshot(seen, secrets)
    assert first not in snapshot
    assert second not in snapshot
    assert '"xsrf-token": "***"' in snapshot


def test_failcode_305_replaces_the_token_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[httpx.Request] = []
    logins = {"count": 0}
    calls = {"count": 0}
    first = str(_load("login-success.json")["headers"]["XSRF-TOKEN"])
    second = str(_load("login-refresh.json")["headers"]["XSRF-TOKEN"])

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "nbi.example.test"
        seen.append(request)
        if request.url.path == "/thirdData/login":
            name = _login_fixture(logins["count"])
            logins["count"] += 1
            return _response(name)
        assert request.url.path == "/thirdData/stations"
        calls["count"] += 1
        if calls["count"] == 1:
            return _response("failcode-305.json")
        return _response("data-ok.json")

    caplog.set_level(logging.DEBUG)
    client = _open(handler)
    try:
        client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert logins["count"] == 2
    assert calls["count"] == 2
    assert seen[1].headers["xsrf-token"] == first
    assert seen[3].headers["xsrf-token"] == second
    _assert_no_secrets(caplog, seen, _secrets(first, second))


def test_a_second_305_does_not_login_again_in_the_same_attempt() -> None:
    logins = {"count": 0}
    paths: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "nbi.example.test"
        paths.append(request.url.path)
        if request.url.path == "/thirdData/login":
            name = _login_fixture(logins["count"])
            logins["count"] += 1
            return _response(name)
        return _response("failcode-305.json")

    client = _open(handler, sleeps=sleeps)
    try:
        with pytest.raises(SourceUnavailableError, match=r"\(305\)"):
            client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert paths == [
        "/thirdData/login",
        "/thirdData/stations",
        "/thirdData/login",
        "/thirdData/stations",
        "/thirdData/stations",
        "/thirdData/login",
        "/thirdData/stations",
        "/thirdData/stations",
        "/thirdData/login",
        "/thirdData/stations",
    ]
    assert sleeps == [0.5, 1.0, 2.0]


def _fail_body(code: int) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "data": None,
            "success": False,
            "failCode": code,
            "params": {},
            "message": "",
        },
    )


def test_unavailable_failcode_is_retried_until_the_call_recovers() -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/thirdData/login":
            return _response("login-success.json")
        calls["count"] += 1
        if calls["count"] == 1:
            return _fail_body(407)
        return _response("data-ok.json")

    client = _open(handler, sleeps=sleeps)
    try:
        payload = client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert payload["failCode"] == 0
    assert calls["count"] == 2
    assert sleeps == [0.5]


def test_contract_failcode_is_not_retried() -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/thirdData/login":
            return _response("login-success.json")
        calls["count"] += 1
        return _fail_body(20003)

    client = _open(handler, sleeps=sleeps)
    try:
        with pytest.raises(SourceContractError, match="failCode 20003"):
            client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert calls["count"] == 1
    assert sleeps == []


def test_server_error_is_retried() -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/thirdData/login":
            return _response("login-success.json")
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(503)
        return _response("data-ok.json")

    client = _open(handler, sleeps=sleeps)
    try:
        payload = client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert payload["success"] is True
    assert calls["count"] == 3
    assert sleeps == [0.5, 1.0]


def test_login_without_a_token_header_does_not_invent_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/thirdData/login"
        return _response("login-missing-token.json")

    client = _open(handler)
    try:
        with pytest.raises(SourceContractError, match="XSRF-TOKEN") as caught:
            client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    text = str(caught.value)
    assert _USER_NAME not in text
    assert _SYSTEM_CODE not in text
    assert "nb-token-example-one" not in text


def test_missing_credentials_do_not_call_login() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(request.url.path)

    client = _open(
        handler,
        northbound_user_name="   ",
        northbound_system_code="   ",
    )
    try:
        with pytest.raises(SourceContractError, match="credentials") as caught:
            client.post_json("/thirdData/stations", {"pageNo": 1})
    finally:
        client.close()

    assert _SYSTEM_CODE not in str(caught.value)


def test_base_url_credentials_are_rejected_without_echoing_them() -> None:
    settings = _settings(
        northbound_base_url=(
            "https://nb-user-example:nb-system-code-example@nbi.example.test"
        ),
    )

    with pytest.raises(SourceContractError, match="credentials") as caught:
        NorthboundClient(settings)

    text = str(caught.value)
    assert "nb-user-example" not in text
    assert "nb-system-code-example" not in text


def test_client_repr_hides_the_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = str(_load("login-success.json")["headers"]["XSRF-TOKEN"])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/thirdData/login":
            return _response("login-success.json")
        return _response("data-ok.json")

    caplog.set_level(logging.DEBUG)
    client = _open(handler)
    try:
        client.post_json("/thirdData/stations", {"pageNo": 1})
        rendered = repr(client)
        logging.getLogger("solaraim.northbound").info("client %s", client)
    finally:
        client.close()

    assert token not in rendered
    assert _USER_NAME not in rendered
    assert _SYSTEM_CODE not in rendered
    assert token not in caplog.text
    assert _SYSTEM_CODE not in caplog.text
