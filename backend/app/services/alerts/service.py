"""Alert lifecycle.

``on_confirmed``, ``refresh``, and ``mark_recovered`` flush and leave the
commit to the caller. ``acknowledge`` and ``resolve`` commit, with one audit
row in the same transaction. Opening and refreshing an alert is not audited.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.core.events import ConfirmedAlertEvent
from app.models.application.alert import Alert
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.base import RepositoryError
from app.services.audit.service import AuditService

_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
_OPEN = "open"
_ACKNOWLEDGED = "acknowledged"
_RESOLVED = "resolved"


@dataclass(frozen=True)
class AlertPage:
    items: list[Alert]
    total: int
    limit: int
    offset: int


class AlertService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._alerts = AlertRepository(session)
        self._assets = AssetRepository(session)
        self._audit = AuditService(session)

    def on_confirmed(self, event: ConfirmedAlertEvent) -> None:
        _require_aware(event.first_detected_at, "first_detected_at")
        _require_aware(event.confirmed_at, "confirmed_at")
        active = self._alerts.get_active(event.string_id, event.fingerprint)
        if active is not None:
            self._raise_seen(active, event.confirmed_at, event.severity)
            return
        try:
            self._alerts.add(_new_alert(event))
        except RepositoryError:
            active = self._alerts.get_active(event.string_id, event.fingerprint)
            if active is None:
                raise
            self._raise_seen(active, event.confirmed_at, event.severity)

    def refresh(
        self,
        string_id: uuid.UUID,
        fingerprint: str,
        seen_at: datetime,
        severity: str,
    ) -> None:
        _require_aware(seen_at, "seen_at")
        active = self._alerts.get_active(string_id, fingerprint)
        if active is None:
            return
        self._raise_seen(active, seen_at, severity)

    def mark_recovered(
        self, string_id: uuid.UUID, fingerprint: str, at: datetime
    ) -> None:
        _require_aware(at, "at")
        active = self._alerts.get_active(string_id, fingerprint)
        if active is None:
            return
        active.recovered_at = at
        self._session.flush()

    def acknowledge(self, alert_id: uuid.UUID, user_id: uuid.UUID) -> Alert:
        alert = self._require(alert_id)
        if alert.status != _OPEN:
            raise InvalidTransitionError(
                f"cannot acknowledge an alert that is {alert.status}"
            )
        alert.status = _ACKNOWLEDGED
        alert.acknowledged_by = user_id
        alert.acknowledged_at = datetime.now(UTC)
        self._audit.record(
            user_id,
            "alert.acknowledge",
            "alert",
            str(alert.id),
            {"from_status": _OPEN, "to_status": _ACKNOWLEDGED},
        )
        self._session.commit()
        return alert

    def resolve(self, alert_id: uuid.UUID, user_id: uuid.UUID, note: str) -> Alert:
        if note.strip() == "":
            raise ValidationError("resolution note is required")
        alert = self._require(alert_id)
        if alert.status not in (_OPEN, _ACKNOWLEDGED):
            raise InvalidTransitionError(
                f"cannot resolve an alert that is {alert.status}"
            )
        from_status = alert.status
        alert.status = _RESOLVED
        alert.resolved_by = user_id
        alert.resolved_at = datetime.now(UTC)
        alert.resolution_note = note
        self._audit.record(
            user_id,
            "alert.resolve",
            "alert",
            str(alert.id),
            {
                "from_status": from_status,
                "to_status": _RESOLVED,
                "note": note,
            },
        )
        self._session.commit()
        return alert

    def get(self, alert_id: uuid.UUID) -> Alert:
        return self._require(alert_id)

    def list(
        self,
        plant_id: uuid.UUID,
        *,
        status: str | None = None,
        severity: str | None = None,
        limit: int,
        offset: int,
    ) -> AlertPage:
        """Alerts on the plant's strings, newest ``confirmed_at`` first."""
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        string_ids = [
            row.id for row in self._assets.list_strings_for_plant(plant_id)
        ]
        chosen_status = _optional(status)
        chosen_severity = _optional(severity)
        return AlertPage(
            items=self._alerts.list_for_strings(
                string_ids,
                status=chosen_status,
                severity=chosen_severity,
                limit=limit,
                offset=offset,
            ),
            total=self._alerts.count_for_strings(
                string_ids, status=chosen_status, severity=chosen_severity
            ),
            limit=limit,
            offset=offset,
        )

    def _require(self, alert_id: uuid.UUID) -> Alert:
        alert = self._alerts.get(alert_id)
        if alert is None:
            raise NotFoundError(f"alert {alert_id} does not exist")
        return alert

    def _raise_seen(self, alert: Alert, seen_at: datetime, severity: str) -> None:
        alert.last_seen_at = seen_at
        if _SEVERITY_RANK[severity] > _SEVERITY_RANK[alert.severity]:
            alert.severity = severity
        alert.recovered_at = None
        self._session.flush()


def _new_alert(event: ConfirmedAlertEvent) -> Alert:
    return Alert(
        string_id=event.string_id,
        fingerprint=event.fingerprint,
        status=_OPEN,
        severity=event.severity,
        first_detected_at=event.first_detected_at,
        confirmed_at=event.confirmed_at,
        last_seen_at=event.confirmed_at,
    )


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"{name} must be timezone-aware")


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    chosen = value.strip()
    if chosen == "":
        return None
    return chosen
