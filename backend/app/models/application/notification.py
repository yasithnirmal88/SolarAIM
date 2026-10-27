import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase


class NotificationHistory(ApplicationBase):
    """One delivery for one recipient. Owned by notifications.

    ``kind`` is ``alert`` (one confirmed alert, ``alert_id`` set) or
    ``digest`` (alerts confirmed in ``[window_start, window_end)``).
    """

    __tablename__ = "notification_history"
    __table_args__ = (
        CheckConstraint("channel IN ('email')", name="channel"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed')", name="status"
        ),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        CheckConstraint("kind IN ('alert', 'digest')", name="kind"),
        CheckConstraint(
            "(kind = 'alert' AND alert_id IS NOT NULL) OR "
            "(kind = 'digest' AND window_start IS NOT NULL "
            "AND window_end IS NOT NULL)",
            name="kind_target",
        ),
        Index(
            "uq_notification_history_digest_window",
            "recipient",
            "window_start",
            unique=True,
            postgresql_where=text("kind = 'digest'"),
        ),
        Index("ix_notification_history_alert_id", "alert_id"),
        Index(
            "ix_notification_history_pending",
            "created_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("alerts.id", ondelete="RESTRICT")
    )
    kind: Mapped[str] = mapped_column(String(16), server_default=text("'alert'"))
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    channel: Mapped[str] = mapped_column(String(32))
    recipient: Mapped[str] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(
        String(16), server_default=text("'pending'")
    )
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
