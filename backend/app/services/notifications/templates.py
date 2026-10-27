"""Plain-text and HTML bodies for a confirmed alert and the hourly digest."""

import html
import uuid
from collections.abc import Iterable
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


def render_digest_message(
    notices: list[AlertNotice],
    window_start: datetime,
    window_end: datetime,
    recipient: str,
    frontend_base_url: str,
) -> NotificationMessage:
    """One message listing the alerts confirmed in ``[window_start, window_end)``.

    Alerts on the same string with the same fingerprint share one line with a
    count.
    """
    base = frontend_base_url.rstrip("/")
    groups: dict[tuple[str, str, str], list[AlertNotice]] = {}
    for notice in notices:
        key = (notice.inverter_code, notice.string_code, notice.fingerprint)
        groups.setdefault(key, []).append(notice)
    window = (
        f"{window_start.strftime('%Y-%m-%d %H:%M')}"
        f" to {window_end.strftime('%H:%M')} UTC"
    )
    header = f"{len(notices)} alert(s) confirmed {window}."
    lines: list[tuple[str, str]] = []
    for (inverter, string, fingerprint), items in sorted(groups.items()):
        newest = max(items, key=lambda item: item.confirmed_at)
        severity = _highest(item.severity for item in items)
        count = f" x{len(items)}" if len(items) > 1 else ""
        plant = f"{newest.plant_name} ({newest.plant_code})"
        text = (
            f"{plant} {inverter}/{string} {fingerprint}{count}"
            f" [{severity}] last confirmed {newest.confirmed_at.isoformat()}"
        )
        lines.append((text, f"{base}/alerts/{newest.alert_id}"))
    text_body = "\n".join(
        [header, "", *(f"- {line}\n  {url}" for line, url in lines), "", f"Alerts: {base}/alerts"]
    )
    items_html = "\n".join(
        f'<li>{html.escape(line)} <a href="{html.escape(url, quote=True)}">Open</a></li>'
        for line, url in lines
    )
    html_body = (
        "<!DOCTYPE html><html><body>\n"
        f"<p>{html.escape(header)}</p>\n<ul>\n{items_html}\n</ul>\n"
        f'<p><a href="{html.escape(base + "/alerts", quote=True)}">Open alerts</a></p>\n'
        "</body></html>"
    )
    return NotificationMessage(
        recipient=recipient,
        subject=f"SolarAIM digest: {len(notices)} alert(s), {window}",
        text_body=text_body,
        html_body=html_body,
    )


_RANK = {"low": 0, "medium": 1, "high": 2}


def _highest(severities: Iterable[str]) -> str:
    best = "low"
    for severity in severities:
        if _RANK.get(severity, 0) > _RANK[best]:
            best = severity
    return best
