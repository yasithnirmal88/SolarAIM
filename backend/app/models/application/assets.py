import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import ApplicationBase

_SOURCE_MAPPING_PRESENT = text(
    "source_key IS NOT NULL AND source_asset_id IS NOT NULL"
)


class Plant(ApplicationBase):
    __tablename__ = "plants"
    __table_args__ = (
        Index(
            "uq_plants_source_mapping",
            "source_key",
            "source_asset_id",
            unique=True,
            postgresql_where=_SOURCE_MAPPING_PRESENT,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    source_key: Mapped[str | None] = mapped_column(String(64))
    source_asset_id: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Inverter(ApplicationBase):
    __tablename__ = "inverters"
    __table_args__ = (
        UniqueConstraint("plant_id", "code"),
        Index(
            "uq_inverters_source_mapping",
            "source_key",
            "source_asset_id",
            unique=True,
            postgresql_where=_SOURCE_MAPPING_PRESENT,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plants.id"))
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    logger_code: Mapped[str | None] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    source_key: Mapped[str | None] = mapped_column(String(64))
    source_asset_id: Mapped[str | None] = mapped_column(String(200))


class SolarString(ApplicationBase):
    __tablename__ = "strings"
    __table_args__ = (
        UniqueConstraint("inverter_id", "code"),
        Index(
            "uq_strings_source_mapping",
            "source_key",
            "source_asset_id",
            unique=True,
            postgresql_where=_SOURCE_MAPPING_PRESENT,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    inverter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("inverters.id"))
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    input_index: Mapped[int] = mapped_column(Integer)
    mppt_group: Mapped[int | None] = mapped_column(Integer)
    monitored: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    source_key: Mapped[str | None] = mapped_column(String(64))
    source_asset_id: Mapped[str | None] = mapped_column(String(200))


class Panel(ApplicationBase):
    __tablename__ = "panels"
    __table_args__ = (
        UniqueConstraint("string_id", "code"),
        UniqueConstraint("string_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    string_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strings.id"))
    code: Mapped[str] = mapped_column(String(64))
    position: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class AssetSourceMapping(ApplicationBase):
    """A confirmed source identity for an existing plant, inverter, or string.

    ``asset_id`` has no foreign key: ``asset_type`` picks the table. Rows are
    inserted when an operator confirms a match. Proposals are not stored.
    """

    __tablename__ = "asset_source_mappings"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('plant', 'inverter', 'string')",
            name="asset_type",
        ),
        UniqueConstraint("source_key", "source_asset_id"),
        UniqueConstraint("asset_type", "asset_id", "source_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_type: Mapped[str] = mapped_column(String(16))
    asset_id: Mapped[uuid.UUID]
    source_key: Mapped[str] = mapped_column(String(64))
    source_asset_id: Mapped[str] = mapped_column(String(200))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
