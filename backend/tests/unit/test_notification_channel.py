import logging
import smtplib

import pytest

from app.core.logging import redact, secrets_from_settings
from app.services.notifications.channel import (
    DeliveryResult,
    EmailChannel,
    NotificationMessage,
)
from tests.unit.test_config import _settings

_PASSWORD = "smtp-secret-value"
_USERNAME = "smtp-user-9f3a"


def _message() -> NotificationMessage:
    return NotificationMessage(
        recipient="ops@example.com",
        subject="SolarAIM high alert on pv01",
        text_body="String: pv01",
        html_body="<p>String: pv01</p>",
    )


class _FakeSmtp:
    calls: list[str] = []
    context: object = None

    def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
        self.calls = []
        _FakeSmtp.calls = self.calls
        assert host == "127.0.0.1"
        assert port == 2525
        assert timeout == 10

    def __enter__(self) -> "_FakeSmtp":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def ehlo(self) -> None:
        self.calls.append("ehlo")

    def starttls(self, context: object = None) -> None:
        self.calls.append("starttls")
        _FakeSmtp.context = context

    def login(self, username: str, password: str) -> None:
        self.calls.append("login")
        assert username == _USERNAME
        assert password == _PASSWORD

    def send_message(self, message: object) -> None:
        self.calls.append("send")
        rendered = str(message)
        assert "ops@example.com" in rendered
        assert _PASSWORD not in rendered
        assert _USERNAME not in rendered


def _channel(**overrides: object) -> EmailChannel:
    values: dict[str, object] = {
        "host": "127.0.0.1",
        "port": 2525,
        "username": _USERNAME,
        "password": _PASSWORD,
        "sender": "alerts@example.com",
    }
    values.update(overrides)
    return EmailChannel(**values)  # type: ignore[arg-type]


def test_starttls_runs_before_login(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(smtplib, "SMTP", _FakeSmtp)
    marker = object()

    result = _channel(ssl_context=marker).send(_message())

    assert result == DeliveryResult(ok=True, error=None)
    assert _FakeSmtp.calls == ["ehlo", "starttls", "ehlo", "login", "send"]
    assert _FakeSmtp.context is marker


def test_login_is_skipped_when_no_username_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(smtplib, "SMTP", _FakeSmtp)

    result = _channel(username="", password="").send(_message())

    assert result.ok is True
    assert _FakeSmtp.calls == ["ehlo", "starttls", "ehlo", "send"]


def test_missing_host_does_not_open_a_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("SMTP should not be constructed")

    monkeypatch.setattr(smtplib, "SMTP", fail)

    result = _channel(host="").send(_message())

    assert result == DeliveryResult(ok=False, error="smtp host is not configured")


def test_credentials_are_not_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class _Boom:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs

        def __enter__(self) -> "_Boom":
            raise smtplib.SMTPAuthenticationError(
                535,
                f"{_USERNAME} {_PASSWORD} rejected".encode(),
            )

        def __exit__(self, *args: object) -> bool:
            return False

    monkeypatch.setattr(smtplib, "SMTP", _Boom)
    caplog.set_level(logging.DEBUG)

    result = _channel().send(_message())

    assert result.ok is False
    assert result.error is not None
    assert _PASSWORD not in result.error
    assert _USERNAME not in result.error
    assert _PASSWORD not in caplog.text
    assert _USERNAME not in caplog.text
    assert "***" in result.error


def test_smtp_secrets_are_redacted_by_the_log_filter() -> None:
    settings = _settings(smtp_password=_PASSWORD, smtp_user=_USERNAME)
    secrets = secrets_from_settings(settings)

    assert _PASSWORD in secrets
    assert _USERNAME in secrets
    assert redact(f"login {_PASSWORD} as {_USERNAME}", secrets) == "login *** as ***"
