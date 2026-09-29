import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase


class BaselineProfile(ApplicationBase):
    __tablename__ = "baseline_profiles"
    __table_args__ = (
        UniqueConstraint(
            "string_id",
            "irradiance_bucket",
            "hour_of_day_local",
            "month",
            "version",
            name="uq_baseline_profiles_cell_version",
        ),
        CheckConstraint(
            "hour_of_day_local BETWEEN 0 AND 23", name="hour_of_day_local"
        ),
        CheckConstraint("month BETWEEN 1 AND 12", name="month"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("sample_count >= 0", name="sample_count_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    string_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strings.id"))
    irradiance_bucket: Mapped[int] = mapped_column(Integer)
    hour_of_day_local: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    expected_current_a: Mapped[float] = mapped_column(Double)
    p10_current_a: Mapped[float] = mapped_column(Double)
    p90_current_a: Mapped[float] = mapped_column(Double)
    sample_count: Mapped[int] = mapped_column(Integer)
    built_from_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    built_from_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
