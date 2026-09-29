import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase


class IngestionCycle(ApplicationBase):
    __tablename__ = "ingestion_cycles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'succeeded', 'partial', 'failed')",
            name="status",
        ),
        CheckConstraint("window_end > window_start", name="window_order"),
        CheckConstraint(
            "readings_received >= 0 AND readings_stored >= 0 "
            "AND readings_rejected >= 0",
            name="counts_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_key: Mapped[str] = mapped_column(String(64))
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    readings_received: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    readings_stored: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    readings_rejected: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    error_summary: Mapped[str | None] = mapped_column(Text)
