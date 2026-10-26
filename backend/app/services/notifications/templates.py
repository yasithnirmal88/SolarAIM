"""Plain-text and HTML bodies for a confirmed alert."""

import html
import uuid
from dataclasses import dataclass
from datetime import datetime

from app.services.notifications.channel import NotificationMessage


@dataclass(frozen=True)
class AlertNotice:
    alert_id: uuid.UUID
    plant_name: str
    plant_code: str
    inverter_code: str
    string_code: str
    fingerprint: str
    severity: str
    first_detected_at: datetime
    confirmed_at: datetime


def render_alert_message(
    notice: AlertNotice, recipient: str, frontend_base_url: str
) -> NotificationMessage:
    url = f"{frontend_base_url.rstrip('/')}/alerts/{notice.alert_id}"
    lines = (
        f"Plant: {notice.plant_name} ({notice.plant_code})",
        f"Inverter: {notice.inverter_code}",
        f"String: {notice.string_code}",
        f"Fingerprint: {notice.fingerprint}",
        f"Severity: {notice.severity}",
        f"First detected: {notice.first_detected_at.isoformat()}",
        f"Confirmed at: {notice.confirmed_at.isoformat()}",
        f"Alert: {url}",
    )
    text = "\n".join(lines)
    paragraphs = "\n".join(f"<p>{html.escape(line)}</p>" for line in lines[:-1])
    link = (
        f'<p><a href="{html.escape(url, quote=True)}">Open the alert</a></p>'
    )
    body = (
        "<!DOCTYPE html><html><body>\n"
        f"{paragraphs}\n{link}\n"
        "</body></html>"
    )
    subject = f"SolarAIM {notice.severity} alert on {notice.string_code}"
    return NotificationMessage(
        recipient=recipient,
        subject=subject,
        text_body=text,
        html_body=body,
    )


def render_test_message(recipient: str) -> NotificationMessage:
    text = "This is a SolarAIM test notification. No alert is attached."
    body = f"<p>{html.escape(text)}</p>"
    return NotificationMessage(
        recipient=recipient,
        subject="SolarAIM test notification",
        text_body=text,
        html_body=body,
    )
