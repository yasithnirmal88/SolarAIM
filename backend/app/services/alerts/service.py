"""Alert lifecycle.

``on_confirmed``, ``refresh``, and ``mark_recovered`` flush and leave the
commit to the caller. ``acknowledge``, ``resolve``, ``shelve`` and
``unshelve`` commit, with one audit row in the same transaction. Opening and
refreshing an alert is not audited.

Shelving hides an active alert for ``SHELVE_HOURS``. An alert counts as
shelved only while ``shelved_until`` is in the future, so it unshelves on
time even before ``expire_shelves`` clears the columns and writes the
``alert.unshelve`` audit row with reason ``expired``.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.core.events import ConfirmedAlertEvent
from app.models.application.alert import Alert
from app.repositories.alerts import AlertGroupRow, AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.base import RepositoryError
from app.services.audit.service import AuditService

_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
_OPEN = "open"
_ACKNOWLEDGED = "acknowledged"
_RESOLVED = "resolved"
SHELVE_HOURS = 2
_SEVERITY_NAMES = {0: "low", 1: "medium", 2: "high"}


@dataclass(frozen=True)
class AlertPage:
    items: list[Alert]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True)
class AlertGroup:
    string_id: uuid.UUID
    fingerprint: str
    count: int
    active_count: int
    severity: str
    first_detected_at: datetime
    last_seen_at: datetime
    latest: Alert


@dataclass(frozen=True)
class AlertGroupPage:
    items: list[AlertGroup]
    total: int
    limit: int
    offset: int


def is_shelved(alert: Alert, now: datetime | None = None) -> bool:
    """True while ``shelved_until`` is in the future."""
    if alert.shelved_until is None:
        return False
    return alert.shelved_until > (now or datetime.now(UTC))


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
        _clear_shelf(alert)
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

    def shelve(
        self,
        alert_id: uuid.UUID,
        user_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Alert:
        """Shelve an active alert for ``SHELVE_HOURS``. Shelving again restarts it."""
        at = now or datetime.now(UTC)
        _require_aware(at, "now")
        alert = self._require(alert_id)
        if alert.status not in (_OPEN, _ACKNOWLEDGED):
            raise InvalidTransitionError(
                f"cannot shelve an alert that is {alert.status}"
            )
        until = at + timedelta(hours=SHELVE_HOURS)
        alert.shelved_until = until
        alert.shelved_by = user_id
        alert.shelved_at = at
        self._audit.record(
            user_id,
            "alert.shelve",
            "alert",
            str(alert.id),
            {
                "status": alert.status,
                "hours": SHELVE_HOURS,
                "until": until.isoformat(),
            },
        )
        self._session.commit()
        return alert

    def unshelve(
        self,
        alert_id: uuid.UUID,
        user_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Alert:
        at = now or datetime.now(UTC)
        alert = self._require(alert_id)
        if not is_shelved(alert, at):
            raise InvalidTransitionError("the alert is not shelved")
        until = alert.shelved_until
        _clear_shelf(alert)
        self._audit.record(
            user_id,
            "alert.unshelve",
            "alert",
            str(alert.id),
            {
                "reason": "manual",
                "until": None if until is None else until.isoformat(),
            },
        )
        self._session.commit()
        return alert

    def expire_shelves(self, now: datetime | None = None) -> int:
        """Clear shelves that have run out, one audit row each. Commits."""
        at = now or datetime.now(UTC)
        _require_aware(at, "now")
        expired = self._alerts.list_shelf_expired(at)
        for alert in expired:
            until = alert.shelved_until
            _clear_shelf(alert)
            self._audit.record(
                None,
                "alert.unshelve",
                "alert",
                str(alert.id),
                {
                    "reason": "expired",
                    "until": None if until is None else until.isoformat(),
                },
            )
        self._session.commit()
        return len(expired)

    def groups(
        self,
        plant_id: uuid.UUID,
        *,
        status: str | None = None,
        severity: str | None = None,
        limit: int,
        offset: int,
    ) -> AlertGroupPage:
        """Alerts grouped by string and fingerprint, newest last seen first."""
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        string_ids = [
            row.id for row in self._assets.list_strings_for_plant(plant_id)
        ]
        rows, total = self._alerts.groups_for_strings(
            string_ids,
            status=_optional(status),
            severity=_optional(severity),
            limit=limit,
            offset=offset,
        )
        latest = self._alerts.get_many([row.latest_alert_id for row in rows])
        return AlertGroupPage(
            items=[_group(row, latest[row.latest_alert_id]) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get(self, alert_id: uuid.UUID) -> Alert:
        return self._require(alert_id)

    def list(
        self,
        plant_id: uuid.UUID,
        *,
        status: str | None = None,
        severity: str | None = None,
        shelved: bool | None = None,
        limit: int,
        offset: int,
    ) -> AlertPage:
        """Alerts on the plant's strings, newest ``confirmed_at`` first.

        ``shelved`` true keeps only shelved alerts, false hides them.
        """
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        string_ids = [
            row.id for row in self._assets.list_strings_for_plant(plant_id)
        ]
        chosen_status = _optional(status)
        chosen_severity = _optional(severity)
        now = datetime.now(UTC)
        return AlertPage(
            items=self._alerts.list_for_strings(
                string_ids,
                status=chosen_status,
                severity=chosen_severity,
                limit=limit,
                offset=offset,
                shelved=shelved,
                now=now,
            ),
            total=self._alerts.count_for_strings(
                string_ids,
                status=chosen_status,
                severity=chosen_severity,
                shelved=shelved,
                now=now,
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


def _clear_shelf(alert: Alert) -> None:
    alert.shelved_until = None
    alert.shelved_by = None
    alert.shelved_at = None


def _group(row: AlertGroupRow, latest: Alert) -> AlertGroup:
    return AlertGroup(
        string_id=row.string_id,
        fingerprint=row.fingerprint,
        count=row.count,
        active_count=row.active_count,
        severity=_SEVERITY_NAMES.get(row.severity_rank, "low"),
        first_detected_at=row.first_detected_at,
        last_seen_at=row.last_seen_at,
        latest=latest,
    )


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
