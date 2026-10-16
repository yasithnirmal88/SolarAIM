import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select

from app.models.application.alert import Alert
from app.repositories.base import Repository

_ACTIVE_STATUSES = ("open", "acknowledged")


def _string_filters(
    string_ids: Sequence[uuid.UUID],
    status: str | None,
    severity: str | None,
) -> list[object]:
    filters: list[object] = [Alert.string_id.in_(tuple(string_ids))]
    if status is not None:
        filters.append(Alert.status == status)
    if severity is not None:
        filters.append(Alert.severity == severity)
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
    ) -> list[Alert]:
        """Newest ``confirmed_at`` first. Empty ``string_ids`` yields nothing."""
        if not string_ids:
            return []
        statement = (
            select(Alert)
            .where(*_string_filters(string_ids, status, severity))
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
    ) -> int:
        if not string_ids:
            return 0
        count = self._session.scalar(
            select(func.count())
            .select_from(Alert)
            .where(*_string_filters(string_ids, status, severity))
        )
        return 0 if count is None else int(count)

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
