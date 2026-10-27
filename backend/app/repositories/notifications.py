"""Append and status updates for notification_history. No other writes."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.models.application.notification import NotificationHistory
from app.repositories.base import Repository, RepositoryError


class NotificationHistoryRepository(Repository):
    def append(self, row: NotificationHistory) -> NotificationHistory:
        self._persist(row)
        return row

    def get(self, history_id: uuid.UUID) -> NotificationHistory | None:
        return self._session.get(NotificationHistory, history_id)

    def update_status(
        self,
        history_id: uuid.UUID,
        *,
        status: str,
        attempts: int,
        last_error: str | None,
    ) -> NotificationHistory:
        row = self.get(history_id)
        if row is None:
            raise RepositoryError("notification history row does not exist")
        row.status = status
        row.attempts = attempts
        row.last_error = last_error
        row.updated_at = datetime.now(UTC)
        self._session.flush()
        return row

    def list_for_alert(self, alert_id: uuid.UUID) -> list[NotificationHistory]:
        statement = (
            select(NotificationHistory)
            .where(NotificationHistory.alert_id == alert_id)
            .order_by(NotificationHistory.created_at, NotificationHistory.id)
        )
        return list(self._session.scalars(statement).all())

    def list_pending(self, max_attempts: int) -> list[NotificationHistory]:
        """Pending rows that still have an attempt left, oldest first."""
        statement = (
            select(NotificationHistory)
            .where(
                NotificationHistory.status == "pending",
                NotificationHistory.attempts < max_attempts,
            )
            .order_by(NotificationHistory.created_at, NotificationHistory.id)
        )
        return list(self._session.scalars(statement).all())

    def digest_exists(self, recipient: str, window_start: datetime) -> bool:
        statement = select(NotificationHistory.id).where(
            NotificationHistory.kind == "digest",
            NotificationHistory.recipient == recipient,
            NotificationHistory.window_start == window_start,
        )
        return self._session.scalar(statement) is not None

    def list_digests(self, limit: int) -> list[NotificationHistory]:
        """Digest rows, newest window first."""
        statement = (
            select(NotificationHistory)
            .where(NotificationHistory.kind == "digest")
            .order_by(
                NotificationHistory.window_start.desc(),
                NotificationHistory.recipient,
            )
            .limit(limit)
        )
        return list(self._session.scalars(statement).all())
