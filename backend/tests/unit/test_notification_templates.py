import uuid
from datetime import UTC, datetime

from app.services.notifications.config import severity_meets_minimum
from app.services.notifications.templates import (
    AlertNotice,
    render_alert_message,
    render_test_message,
)

_ALERT_ID = uuid.UUID("44444444-4444-4444-8444-444444444441")
_WHEN = datetime(2026, 9, 28, 5, 35, tzinfo=UTC)
_CONFIRMED = datetime(2026, 9, 28, 5, 45, tzinfo=UTC)


def _notice() -> AlertNotice:
    return AlertNotice(
        alert_id=_ALERT_ID,
        plant_name="Vallibel Dolahena - Plant 1",
        plant_code="plant-1",
        inverter_code="mdb1-inverter-01",
        string_code="pv<01>",
        fingerprint="low_current",
        severity="high",
        first_detected_at=_WHEN,
        confirmed_at=_CONFIRMED,
    )


def test_alert_template_includes_the_notice_and_escapes_html() -> None:
    message = render_alert_message(
        _notice(), "ops@example.com", "http://localhost:5173/"
    )

    assert message.recipient == "ops@example.com"
    assert message.subject == "SolarAIM high alert on pv<01>"
    assert "Plant: Vallibel Dolahena - Plant 1 (plant-1)" in message.text_body
    assert "Inverter: mdb1-inverter-01" in message.text_body
    assert "String: pv<01>" in message.text_body
    assert "Fingerprint: low_current" in message.text_body
    assert "Severity: high" in message.text_body
    assert f"First detected: {_WHEN.isoformat()}" in message.text_body
    assert f"Confirmed at: {_CONFIRMED.isoformat()}" in message.text_body
    assert (
        f"Alert: http://localhost:5173/alerts/{_ALERT_ID}" in message.text_body
    )
    assert "pv&lt;01&gt;" in message.html_body
    assert f'href="http://localhost:5173/alerts/{_ALERT_ID}"' in message.html_body
    assert "pv<01>" not in message.html_body


def test_test_message_has_no_alert() -> None:
    message = render_test_message("ops@example.com")

    assert message.subject == "SolarAIM test notification"
    assert "No alert is attached." in message.text_body
    assert "No alert is attached." in message.html_body


def test_severity_filter_keeps_the_minimum_and_above() -> None:
    assert severity_meets_minimum("low", "low") is True
    assert severity_meets_minimum("medium", "low") is True
    assert severity_meets_minimum("high", "low") is True
    assert severity_meets_minimum("low", "medium") is False
    assert severity_meets_minimum("medium", "medium") is True
    assert severity_meets_minimum("high", "medium") is True
    assert severity_meets_minimum("low", "high") is False
    assert severity_meets_minimum("medium", "high") is False
    assert severity_meets_minimum("high", "high") is True
    assert severity_meets_minimum("critical", "low") is False
    assert severity_meets_minimum("high", "critical") is False


def test_digest_template_groups_and_escapes() -> None:
    from dataclasses import replace

    from app.services.notifications.templates import render_digest_message

    first = _notice()
    repeat = replace(
        first,
        alert_id=uuid.UUID("44444444-4444-4444-8444-444444444442"),
        severity="low",
        confirmed_at=datetime(2026, 9, 28, 5, 55, tzinfo=UTC),
    )
    other = replace(first, string_code="pv02", fingerprint="zero_current", severity="medium")
    start = datetime(2026, 9, 28, 5, 0, tzinfo=UTC)
    end = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)

    message = render_digest_message(
        [first, repeat, other], start, end, "ops@example.com", "http://host/"
    )

    assert message.recipient == "ops@example.com"
    assert message.subject == "SolarAIM digest: 3 alert(s), 2026-09-28 05:00 to 06:00 UTC"
    assert "pv<01> low_current x2 [high]" in message.text_body
    assert "http://host/alerts/44444444-4444-4444-8444-444444444442" in message.text_body
    assert "pv02 zero_current [medium]" in message.text_body
    assert "pv&lt;01&gt;" in message.html_body
    assert "pv<01>" not in message.html_body


def test_delivery_mode_parsing() -> None:
    import pytest

    from app.core.errors import ValidationError
    from app.services.notifications.config import (
        notification_default,
        prepare_notification_value,
    )

    assert notification_default("delivery_mode") == "immediate"
    assert prepare_notification_value("delivery_mode", "hourly_digest") == "hourly_digest"
    for bad in ("daily", "", None, True):
        with pytest.raises(ValidationError):
            prepare_notification_value("delivery_mode", bad)
