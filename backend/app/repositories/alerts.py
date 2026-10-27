import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by

from app.models.application.alert import Alert
from app.repositories.base import Repository

_ACTIVE_STATUSES = ("open", "acknowledged")
_SEVERITY_RANK = case(
    (Alert.severity == "high", 2), (Alert.severity == "medium", 1), else_=0
)


@dataclass(frozen=True)
class AlertGroupRow:
    """Alerts sharing one string and one fingerprint."""

    string_id: uuid.UUID
    fingerprint: str
    count: int
    active_count: int
    severity_rank: int
    first_detected_at: datetime
    last_seen_at: datetime
    latest_alert_id: uuid.UUID


def _string_filters(
    string_ids: Sequence[uuid.UUID],
    status: str | None,
    severity: str | None,
    shelved: bool | None = None,
    now: datetime | None = None,
) -> list[object]:
    filters: list[object] = [Alert.string_id.in_(tuple(string_ids))]
    if status is not None:
        filters.append(Alert.status == status)
    if severity is not None:
        filters.append(Alert.severity == severity)
    if shelved is not None and now is not None:
        is_shelved = Alert.shelved_until.is_not(None) & (Alert.shelved_until > now)
        filters.append(is_shelved if shelved else ~is_shelved)
    return filters


class AlertRepository(Repository):
    def add(self, alert: Alert) -> Alert:
        self._persist(alert)
        return alert

    def get(self, alert_id: uuid.UUID) -> Alert | None:
        return self._session.get(Alert, alert_id)

    def get_active(self, string_id: uuid.UUID, fingerprint: str) -> Alert | None:
        return self._session.scalar(
            select(Alert).where(
                Alert.string_id == string_id,
                Alert.fingerprint == fingerprint,
                Alert.status.in_(_ACTIVE_STATUSES),
            )
        )

    def list_active_unrecovered(self, string_id: uuid.UUID) -> list[Alert]:
        """Active alerts on the string that have no ``recovered_at``."""
        statement = (
            select(Alert)
            .where(
                Alert.string_id == string_id,
                Alert.status.in_(_ACTIVE_STATUSES),
                Alert.recovered_at.is_(None),
            )
            .order_by(Alert.fingerprint)
        )
        return list(self._session.scalars(statement).all())

    def count_active_for_strings(self, string_ids: Sequence[uuid.UUID]) -> int:
        """Alerts in ``open`` or ``acknowledged`` on these strings."""
        if not string_ids:
            return 0
        count = self._session.scalar(
            select(func.count())
            .select_from(Alert)
            .where(
                Alert.string_id.in_(tuple(string_ids)),
                Alert.status.in_(_ACTIVE_STATUSES),
            )
        )
        return 0 if count is None else int(count)

    def list_for_strings(
        self,
        string_ids: Sequence[uuid.UUID],
        *,
        status: str | None,
        severity: str | None,
        limit: int,
        offset: int,
        shelved: bool | None = None,
        now: datetime | None = None,
    ) -> list[Alert]:
        """Newest ``confirmed_at`` first. Empty ``string_ids`` yields nothing."""
        if not string_ids:
            return []
        statement = (
            select(Alert)
            .where(*_string_filters(string_ids, status, severity, shelved, now))
            .order_by(Alert.confirmed_at.desc(), Alert.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def count_for_strings(
        self,
        string_ids: Sequence[uuid.UUID],
        *,
        status: str | None,
        severity: str | None,
        shelved: bool | None = None,
        now: datetime | None = None,
    ) -> int:
        if not string_ids:
            return 0
        count = self._session.scalar(
            select(func.count())
            .select_from(Alert)
            .where(*_string_filters(string_ids, status, severity, shelved, now))
        )
        return 0 if count is None else int(count)

    def groups_for_strings(
        self,
        string_ids: Sequence[uuid.UUID],
        *,
        status: str | None,
        severity: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[AlertGroupRow], int]:
        """Groups by string and fingerprint, newest ``last_seen_at`` first.

        Filters apply to the alerts before grouping. Returns the page and the
        total number of groups.
        """
        if not string_ids:
            return [], 0
        filters = _string_filters(string_ids, status, severity)
        last_seen = func.max(Alert.last_seen_at)
        latest = func.array_agg(
            aggregate_order_by(
                Alert.id, Alert.confirmed_at.desc(), Alert.id.desc()
            )
        )[1]
        statement = (
            select(
                Alert.string_id,
                Alert.fingerprint,
                func.count(),
                func.count().filter(Alert.status.in_(_ACTIVE_STATUSES)),
                func.max(_SEVERITY_RANK),
                func.min(Alert.first_detected_at),
                last_seen,
                latest,
            )
            .where(*filters)
            .group_by(Alert.string_id, Alert.fingerprint)
            .order_by(last_seen.desc(), Alert.string_id, Alert.fingerprint)
            .limit(limit)
            .offset(offset)
        )
        rows = [
            AlertGroupRow(
                string_id=row[0],
                fingerprint=row[1],
                count=int(row[2]),
                active_count=int(row[3]),
                severity_rank=int(row[4]),
                first_detected_at=row[5],
                last_seen_at=row[6],
                latest_alert_id=row[7],
            )
            for row in self._session.execute(statement)
        ]
        total = self._session.scalar(
            select(func.count()).select_from(
                select(Alert.string_id, Alert.fingerprint)
                .where(*filters)
                .group_by(Alert.string_id, Alert.fingerprint)
                .subquery()
            )
        )
        return rows, 0 if total is None else int(total)

    def get_many(self, alert_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Alert]:
        if not alert_ids:
            return {}
        rows = self._session.scalars(
            select(Alert).where(Alert.id.in_(tuple(alert_ids)))
        ).all()
        return {row.id: row for row in rows}

    def list_shelf_expired(self, now: datetime) -> list[Alert]:
        """Alerts whose ``shelved_until`` is at or before ``now``."""
        statement = (
            select(Alert)
            .where(Alert.shelved_until.is_not(None), Alert.shelved_until <= now)
            .order_by(Alert.shelved_until, Alert.id)
        )
        return list(self._session.scalars(statement).all())

    def list_confirmed_between(self, start: datetime, end: datetime) -> list[Alert]:
        """Alerts confirmed in ``[start, end)``, oldest first."""
        statement = (
            select(Alert)
            .where(Alert.confirmed_at >= start, Alert.confirmed_at < end)
            .order_by(Alert.confirmed_at, Alert.id)
        )
        return list(self._session.scalars(statement).all())

    def exclusion_intervals(
        self, string_ids: Sequence[uuid.UUID], start: datetime, end: datetime
    ) -> list[tuple[uuid.UUID, datetime, datetime | None]]:
        """``[first_detected_at, until)`` per alert overlapping ``[start, end]``.

        ``until`` is the earlier of ``resolved_at`` and ``recovered_at``, or
        ``None`` when both are null. Status is not considered.
        """
        if not string_ids:
            return []
        # PostgreSQL LEAST ignores nulls.
        until = func.least(Alert.resolved_at, Alert.recovered_at)
        statement = (
            select(Alert.string_id, Alert.first_detected_at, until)
            .where(
                Alert.string_id.in_(tuple(string_ids)),
                Alert.first_detected_at <= end,
                or_(until.is_(None), until > start),
            )
            .order_by(Alert.string_id, Alert.first_detected_at)
        )
        return [tuple(row) for row in self._session.execute(statement)]
