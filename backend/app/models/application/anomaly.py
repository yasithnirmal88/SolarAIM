import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase


class AnomalyEvaluation(ApplicationBase):
    __tablename__ = "anomaly_evaluations"
    __table_args__ = (
        UniqueConstraint("string_id", "cycle_id"),
        CheckConstraint(
            "outcome IN ('normal', 'abnormal', 'ineligible')", name="outcome"
        ),
        CheckConstraint(
            "baseline_level IN ('string', 'inverter', 'plant', 'neighbour')",
            name="baseline_level",
        ),
        CheckConstraint(
            "baseline_confidence IN ('high', 'medium', 'low')",
            name="baseline_confidence",
        ),
        CheckConstraint("severity IN ('high', 'medium', 'low')", name="severity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    string_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strings.id"))
    cycle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_cycles.id"))
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_current_a: Mapped[float | None] = mapped_column(Double)
    expected_current_a: Mapped[float | None] = mapped_column(Double)
    deviation_ratio: Mapped[float | None] = mapped_column(Double)
    irradiance_w_m2: Mapped[float | None] = mapped_column(Double)
    baseline_level: Mapped[str | None] = mapped_column(String(16))
    baseline_confidence: Mapped[str | None] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(16))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    ineligibility_reason: Mapped[str | None] = mapped_column(String(64))
    severity: Mapped[str | None] = mapped_column(String(16))
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    context_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class AnomalyConfirmationState(ApplicationBase):
    __tablename__ = "anomaly_confirmation_states"
    __table_args__ = (
        UniqueConstraint("string_id", "fingerprint"),
        CheckConstraint("state IN ('none', 'potential', 'confirmed')", name="state"),
        CheckConstraint(
            "consecutive_count >= 0", name="consecutive_count_non_negative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    string_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strings.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), server_default=text("'none'"))
    consecutive_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    first_abnormal_cycle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_cycles.id")
    )
    last_abnormal_cycle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_cycles.id")
    )
    last_evaluated_cycle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_cycles.id")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
