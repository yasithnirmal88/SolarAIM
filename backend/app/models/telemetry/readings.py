import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Double,
    Index,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import TelemetryBase

# Asset and cycle ids point into the application database, so they carry no
# foreign keys. Every unique key includes observed_at, as hypertables require.


class StringReading(TelemetryBase):
    __tablename__ = "string_readings"
    __table_args__ = (
        PrimaryKeyConstraint("reading_id", "observed_at"),
        UniqueConstraint(
            "observed_at",
            "source_key",
            "string_id",
            name="uq_string_readings_identity",
        ),
        Index(
            "uq_string_readings_source_record",
            "observed_at",
            "source_key",
            "source_record_id",
            unique=True,
            postgresql_where=text("source_record_id IS NOT NULL"),
        ),
        Index("ix_string_readings_ingestion_cycle_id", "ingestion_cycle_id"),
    )

    reading_id: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4)
    string_id: Mapped[uuid.UUID]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    ingestion_cycle_id: Mapped[uuid.UUID]
    source_key: Mapped[str] = mapped_column(String(64))
    source_record_id: Mapped[str | None] = mapped_column(String(200))
    current_a: Mapped[float] = mapped_column(Double)
    voltage_v: Mapped[float | None] = mapped_column(Double)
    quality: Mapped[str] = mapped_column(Text)


Index(
    "ix_string_readings_string_id_observed_at",
    StringReading.string_id,
    StringReading.observed_at.desc(),
)


class InverterReading(TelemetryBase):
    __tablename__ = "inverter_readings"
    __table_args__ = (
        PrimaryKeyConstraint("observed_at", "source_key", "inverter_id"),
    )

    inverter_id: Mapped[uuid.UUID]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingestion_cycle_id: Mapped[uuid.UUID]
    source_key: Mapped[str] = mapped_column(String(64))
    active_power_kw: Mapped[float | None] = mapped_column(Double)
    status_text: Mapped[str | None] = mapped_column(Text)
    status_norm: Mapped[str | None] = mapped_column(String(32))
    daily_energy_kwh: Mapped[float | None] = mapped_column(Double)
    internal_temp_c: Mapped[float | None] = mapped_column(Double)


class EnvironmentReading(TelemetryBase):
    __tablename__ = "environment_readings"
    __table_args__ = (
        PrimaryKeyConstraint("observed_at", "source_key", "plant_id"),
    )

    plant_id: Mapped[uuid.UUID]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingestion_cycle_id: Mapped[uuid.UUID]
    source_key: Mapped[str] = mapped_column(String(64))
    irradiance_w_m2: Mapped[float | None] = mapped_column(Double)
    ambient_temp_c: Mapped[float | None] = mapped_column(Double)
    module_temp_c: Mapped[float | None] = mapped_column(Double)
    wind_speed_ms: Mapped[float | None] = mapped_column(Double)


Index(
    "ix_environment_readings_plant_id_observed_at",
    EnvironmentReading.plant_id,
    EnvironmentReading.observed_at.desc(),
)


class PlantReading(TelemetryBase):
    __tablename__ = "plant_readings"
    __table_args__ = (
        PrimaryKeyConstraint("observed_at", "source_key", "plant_id"),
    )

    plant_id: Mapped[uuid.UUID]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingestion_cycle_id: Mapped[uuid.UUID]
    source_key: Mapped[str] = mapped_column(String(64))
    active_power_kw: Mapped[float | None] = mapped_column(Double)
    daily_yield_kwh: Mapped[float | None] = mapped_column(Double)
    total_yield_kwh: Mapped[float | None] = mapped_column(Double)
