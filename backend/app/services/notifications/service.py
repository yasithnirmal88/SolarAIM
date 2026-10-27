"""Deliver confirmed alerts and retry rows that are still pending.

Recovery mail is not implemented. ``notifications.notify_recovery`` is stored
and defaults to false. Analysis does not emit a recovery event.

With ``notifications.delivery_mode`` set to ``hourly_digest`` a confirmed
alert sends nothing at once. ``send_digest`` sends one message per recipient
for the alerts confirmed in the previous whole UTC hour, skipping shelved
alerts and those under ``min_severity``. Digest rows use the same history
table and the same retry as alert rows.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationError
from app.core.events import ConfirmedAlertEvent
from app.models.application.alert import Alert
from app.models.application.notification import NotificationHistory
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.configuration import ConfigurationRepository
from app.repositories.notifications import NotificationHistoryRepository
from app.repositories.users import UserRepository
from app.services.notifications.channel import (
    DeliveryResult,
    EmailChannel,
    NotificationChannel,
    NotificationMessage,
)
from app.services.alerts.service import is_shelved
from app.services.notifications.config import (
    CATEGORY,
    DELIVERY_MODE,
    EMAIL_CHANNEL,
    HOURLY_DIGEST,
    MAX_ATTEMPTS,
    MIN_SEVERITY,
    RECIPIENTS,
    notification_default,
    prepare_notification_value,
    severity_meets_minimum,
)
from app.services.notifications.templates import (
    AlertNotice,
    render_alert_message,
    render_digest_message,
    render_test_message,
)

DIGEST = "digest"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TestDelivery:
    recipient: str
    status: str
    error: str | None


class NotificationService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        channel: NotificationChannel | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._channel = (
            _email_channel(settings) if channel is None else channel
        )
        self._history = NotificationHistoryRepository(session)
        self._alerts = AlertRepository(session)
        self._assets = AssetRepository(session)
        self._configuration = ConfigurationRepository(session)
        self._users = UserRepository(session)

    def on_confirmed(self, event: ConfirmedAlertEvent) -> None:
        """One pending row per recipient, then one delivery attempt.

        Does not commit. A failed attempt stays ``pending``.
        """
        if self.delivery_mode() == HOURLY_DIGEST:
            return
        if not severity_meets_minimum(event.severity, self._min_severity()):
            return
        recipients = self._recipients()
        if not recipients:
            return
        alert = self._alerts.get_active(event.string_id, event.fingerprint)
        if alert is None:
            logger.warning(
                "notification skipped: no active alert string_id=%s",
                event.string_id,
            )
            return
        notice = self._notice(alert)
        for recipient in recipients:
            row = self._history.append(
                NotificationHistory(
                    alert_id=alert.id,
                    channel=EMAIL_CHANNEL,
                    recipient=recipient,
                    status="pending",
                    attempts=0,
                )
            )
            if notice is None:
                self._record(
                    row,
                    DeliveryResult(ok=False, error="alert assets not found"),
                )
                continue
            self._deliver(
                row,
                render_alert_message(
                    notice, recipient, self._settings.frontend_base_url
                ),
            )

    def delivery_mode(self) -> str:
        value = self._stored(DELIVERY_MODE)
        return value if isinstance(value, str) else str(
            notification_default(DELIVERY_MODE)
        )

    def send_digest(self, now: datetime | None = None) -> int:
        """Send the digest for the previous whole UTC hour. Commits.

        Returns the number of history rows written. Nothing is sent when the
        mode is not ``hourly_digest``, when no alert qualifies, or when a
        recipient already has a row for this window.
        """
        at = now or datetime.now(UTC)
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        if self.delivery_mode() != HOURLY_DIGEST:
            return 0
        window_end = at.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        window_start = window_end - timedelta(hours=1)
        notices = self._digest_notices(window_start, window_end, at)
        if not notices:
            return 0
        written = 0
        for recipient in self._recipients():
            if self._history.digest_exists(recipient, window_start):
                continue
            row = self._history.append(
                NotificationHistory(
                    alert_id=None,
                    kind=DIGEST,
                    window_start=window_start,
                    window_end=window_end,
                    channel=EMAIL_CHANNEL,
                    recipient=recipient,
                    status="pending",
                    attempts=0,
                )
            )
            self._deliver(
                row,
                render_digest_message(
                    notices,
                    window_start,
                    window_end,
                    recipient,
                    self._settings.frontend_base_url,
                ),
            )
            self._session.commit()
            written += 1
        return written

    def list_digests(self, limit: int = 50) -> list[NotificationHistory]:
        return self._history.list_digests(limit)

    def _digest_notices(
        self, start: datetime, end: datetime, now: datetime
    ) -> list[AlertNotice]:
        minimum = self._min_severity()
        notices: list[AlertNotice] = []
        for alert in self._alerts.list_confirmed_between(start, end):
            if is_shelved(alert, now):
                continue
            if not severity_meets_minimum(alert.severity, minimum):
                continue
            notice = self._notice(alert)
            if notice is not None:
                notices.append(notice)
        return notices

    def retry_pending(self) -> None:
        """One attempt for each pending row, committed per row."""
        pending_ids = [
            row.id for row in self._history.list_pending(MAX_ATTEMPTS)
        ]
        for history_id in pending_ids:
            row = self._history.get(history_id)
            if row is None or row.status != "pending":
                continue
            if row.attempts >= MAX_ATTEMPTS:
                continue
            self._retry_one(row)
            self._session.commit()

    def send_test(self) -> list[TestDelivery]:
        """Send one test message per recipient. Nothing is stored."""
        recipients = self._recipients()
        if not recipients:
            raise ValidationError(
                "notification recipients are not configured"
            )
        results: list[TestDelivery] = []
        for recipient in recipients:
            result = self._channel.send(render_test_message(recipient))
            results.append(
                TestDelivery(
                    recipient=recipient,
                    status="sent" if result.ok else "failed",
                    error=None if result.ok else result.error,
                )
            )
        return results

    def list_for_alert(self, alert_id: uuid.UUID) -> list[NotificationHistory]:
        if self._alerts.get(alert_id) is None:
            raise NotFoundError(f"alert {alert_id} does not exist")
        return self._history.list_for_alert(alert_id)

    def _retry_one(self, row: NotificationHistory) -> None:
        if row.kind == DIGEST:
            self._retry_digest(row)
            return
        alert = None if row.alert_id is None else self._alerts.get(row.alert_id)
        if alert is None:
            self._history.update_status(
                row.id,
                status="failed",
                attempts=row.attempts,
                last_error="alert not found",
            )
            return
        notice = self._notice(alert)
        if notice is None:
            self._record(
                row, DeliveryResult(ok=False, error="alert assets not found")
            )
            return
        self._deliver(
            row,
            render_alert_message(
                notice, row.recipient, self._settings.frontend_base_url
            ),
        )

    def _retry_digest(self, row: NotificationHistory) -> None:
        if row.window_start is None or row.window_end is None:
            self._history.update_status(
                row.id,
                status="failed",
                attempts=row.attempts,
                last_error="digest window missing",
            )
            return
        notices = self._digest_notices(
            row.window_start, row.window_end, datetime.now(UTC)
        )
        if not notices:
            self._history.update_status(
                row.id,
                status="failed",
                attempts=row.attempts,
                last_error="no alerts left for the digest",
            )
            return
        self._deliver(
            row,
            render_digest_message(
                notices,
                row.window_start,
                row.window_end,
                row.recipient,
                self._settings.frontend_base_url,
            ),
        )

    def _deliver(
        self, row: NotificationHistory, message: NotificationMessage
    ) -> None:
        self._record(row, self._channel.send(message))

    def _record(self, row: NotificationHistory, result: DeliveryResult) -> None:
        attempts = row.attempts + 1
        if result.ok:
            self._history.update_status(
                row.id, status="sent", attempts=attempts, last_error=None
            )
            return
        status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
        self._history.update_status(
            row.id,
            status=status,
            attempts=attempts,
            last_error=result.error,
        )

    def _notice(self, alert: Alert) -> AlertNotice | None:
        solar_string = self._assets.get_string(alert.string_id)
        if solar_string is None:
            return None
        inverter = self._assets.get_inverter(solar_string.inverter_id)
        if inverter is None:
            return None
        plant = self._assets.get_plant(inverter.plant_id)
        if plant is None:
            return None
        return AlertNotice(
            alert_id=alert.id,
            plant_name=plant.name,
            plant_code=plant.code,
            inverter_code=inverter.code,
            string_code=solar_string.code,
            fingerprint=alert.fingerprint,
            severity=alert.severity,
            first_detected_at=alert.first_detected_at,
            confirmed_at=alert.confirmed_at,
        )

    def _recipients(self) -> list[str]:
        """Configured addresses plus active users who opted in and have an email."""
        configured = self._stored(RECIPIENTS)
        if not isinstance(configured, list):
            configured = []
        addresses: list[str] = []
        seen: set[str] = set()
        for item in [*configured, *self._users.alert_recipient_emails()]:
            if not isinstance(item, str) or item in seen:
                continue
            seen.add(item)
            addresses.append(item)
        return addresses

    def _min_severity(self) -> str:
        value = self._stored(MIN_SEVERITY)
        if isinstance(value, str):
            return value
        return str(notification_default(MIN_SEVERITY))

    def _stored(self, key: str) -> object:
        row = self._configuration.get(CATEGORY, key)
        if row is None:
            return notification_default(key)
        try:
            return prepare_notification_value(key, row.value_json)
        except ValidationError:
            logger.warning("notification configuration ignored key=%s", key)
            return notification_default(key)


def _email_channel(settings: Settings) -> EmailChannel:
    return EmailChannel(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_user.get_secret_value(),
        password=settings.smtp_password.get_secret_value(),
        sender=settings.smtp_from,
    )
