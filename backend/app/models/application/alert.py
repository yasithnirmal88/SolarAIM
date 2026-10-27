import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase


class Alert(ApplicationBase):
    __tablename__ = "alerts"
    __table_args__ = (
        Index(
            "uq_alerts_active_string_fingerprint",
            "string_id",
            "fingerprint",
            unique=True,
            postgresql_where=text("status IN ('open', 'acknowledged')"),
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved')", name="status"
        ),
        CheckConstraint("severity IN ('high', 'medium', 'low')", name="severity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    string_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strings.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'open'"))
    severity: Mapped[str] = mapped_column(String(16))
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    shelved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shelved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    shelved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
