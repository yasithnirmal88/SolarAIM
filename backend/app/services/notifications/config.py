"""Notification configuration stored in system_configuration.

SMTP credentials are not here. They stay on Settings.
"""

import re
from typing import Any

from app.core.errors import ValidationError

CATEGORY = "notifications"
RECIPIENTS = "recipients"
MIN_SEVERITY = "min_severity"
NOTIFY_RECOVERY = "notify_recovery"
DELIVERY_MODE = "delivery_mode"
NOTIFICATION_KEYS = (RECIPIENTS, MIN_SEVERITY, NOTIFY_RECOVERY, DELIVERY_MODE)

IMMEDIATE = "immediate"
HOURLY_DIGEST = "hourly_digest"
DELIVERY_MODES = frozenset({IMMEDIATE, HOURLY_DIGEST})
DEFAULT_DELIVERY_MODE = IMMEDIATE

DEFAULT_MIN_SEVERITY = "low"
DEFAULT_NOTIFY_RECOVERY = False
EMAIL_CHANNEL = "email"
MAX_ATTEMPTS = 5
RETRY_INTERVAL_MINUTES = 5

_SEVERITIES = frozenset({"low", "medium", "high"})
_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_RECIPIENT_LENGTH = 320


def notification_default(key: str) -> Any:
    if key == RECIPIENTS:
        return []
    if key == MIN_SEVERITY:
        return DEFAULT_MIN_SEVERITY
    if key == NOTIFY_RECOVERY:
        return DEFAULT_NOTIFY_RECOVERY
    if key == DELIVERY_MODE:
        return DEFAULT_DELIVERY_MODE
    raise ValidationError("configuration value is not valid")


def prepare_notification_value(key: str, value: Any) -> Any:
    if key == RECIPIENTS:
        return parse_recipients(value)
    if key == MIN_SEVERITY:
        return parse_min_severity(value)
    if key == NOTIFY_RECOVERY:
        return parse_notify_recovery(value)
    if key == DELIVERY_MODE:
        return parse_delivery_mode(value)
    raise ValidationError("configuration value is not valid")


def parse_recipients(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ValidationError("configuration value is not valid")
    seen: set[str] = set()
    addresses: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValidationError("configuration value is not valid")
        address = item.strip()
        if (
            len(address) > _MAX_RECIPIENT_LENGTH
            or _EMAIL.fullmatch(address) is None
        ):
            raise ValidationError("configuration value is not valid")
        if address in seen:
            continue
        seen.add(address)
        addresses.append(address)
    return addresses


def parse_min_severity(value: Any) -> str:
    if not isinstance(value, str) or value not in _SEVERITIES:
        raise ValidationError("configuration value is not valid")
    return value


def parse_notify_recovery(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValidationError("configuration value is not valid")
    return value


def parse_delivery_mode(value: Any) -> str:
    if not isinstance(value, str) or value not in DELIVERY_MODES:
        raise ValidationError("configuration value is not valid")
    return value


def severity_meets_minimum(severity: str, minimum: str) -> bool:
    actual = _SEVERITY_RANK.get(severity)
    floor = _SEVERITY_RANK.get(minimum)
    if actual is None or floor is None:
        return False
    return actual >= floor
