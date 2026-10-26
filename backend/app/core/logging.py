import logging
import re
import sys
from collections.abc import Sequence
from urllib.parse import urlsplit

from app.core.config import Settings

_HANDLER_NAME = "solaraim"
_URL_USERINFO = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]*:)[^@\s]+@")
_SENSITIVE_PARAM = re.compile(
    r"((?:password|passwd|secret|token|api_key)=)([^&\s]+)",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(?i)(bearer\s+)\S+")
_MIN_SECRET_LENGTH = 4


def redact(text: str, secrets: Sequence[str]) -> str:
    text = _URL_USERINFO.sub(r"\1***@", text)
    text = _SENSITIVE_PARAM.sub(r"\1***", text)
    text = _BEARER.sub(r"\1***", text)
    for secret in secrets:
        if len(secret) >= _MIN_SECRET_LENGTH and secret in text:
            text = text.replace(secret, "***")
    return text


def secrets_from_settings(settings: Settings) -> tuple[str, ...]:
    found = [settings.jwt_secret.get_secret_value()]
    for secret in (
        settings.smtp_password.get_secret_value(),
        settings.smtp_user.get_secret_value(),
    ):
        if secret:
            found.append(secret)
    for url in (settings.application_database_url, settings.telemetry_database_url):
        password = urlsplit(url).password
        if password:
            found.append(password)
    unique = list(dict.fromkeys(found))
    unique.sort(key=len, reverse=True)
    return tuple(unique)


class RedactionFilter(logging.Filter):
    def __init__(self, secrets: Sequence[str]) -> None:
        super().__init__()
        self._secrets = tuple(secrets)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg, self._secrets)
        if isinstance(record.args, dict):
            record.args = {
                key: _redact_value(value, self._secrets)
                for key, value in record.args.items()
            }
        elif isinstance(record.args, tuple):
            record.args = tuple(
                _redact_value(value, self._secrets) for value in record.args
            )
        return True


class RedactingFormatter(logging.Formatter):
    def __init__(self, secrets: Sequence[str]) -> None:
        super().__init__(
            fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        self._secrets = tuple(secrets)

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record), self._secrets)


def configure_logging(settings: Settings) -> None:
    secrets = secrets_from_settings(settings)
    root = logging.getLogger()
    root.setLevel(settings.log_level)
    for handler in list(root.handlers):
        if handler.name == _HANDLER_NAME:
            root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler.name = _HANDLER_NAME
    handler.setFormatter(RedactingFormatter(secrets))
    handler.addFilter(RedactionFilter(secrets))
    root.addHandler(handler)


def _redact_value(value: object, secrets: Sequence[str]) -> object:
    if isinstance(value, str):
        return redact(value, secrets)
    return value
