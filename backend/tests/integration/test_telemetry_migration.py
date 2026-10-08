from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.engine import Engine

import app.models.telemetry  # noqa: F401
from app.core.config import get_settings
from app.database.base import TelemetryBase
from app.database.telemetry import get_telemetry_engine

TELEMETRY_TABLES = {
    "string_readings",
    "inverter_readings",
    "environment_readings",
    "plant_readings",
}


@pytest.fixture
def engine(telemetry_database: None) -> Iterator[Engine]:
    # No pooling: a pooled backend would outlive the extension drop below.
    engine = create_engine(
        get_settings().telemetry_database_url, poolclass=pool.NullPool
    )
    yield engine
    engine.dispose()


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def _hypertables(engine: Engine) -> dict[str, str]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT hypertable_name, column_name "
                "FROM timescaledb_information.dimensions "
                "WHERE hypertable_schema = 'public'"
            )
        )
        return {row.hypertable_name: row.column_name for row in rows}


def _index(engine: Engine, table: str, name: str) -> dict[str, Any]:
    indexes = {index["name"]: index for index in inspect(engine).get_indexes(table)}
    return dict(indexes[name])


def test_readings_tables_are_hypertables_on_observed_at(engine: Engine) -> None:
    assert _tables(engine) == TELEMETRY_TABLES
    assert _hypertables(engine) == {table: "observed_at" for table in TELEMETRY_TABLES}


def test_head_matches_models(engine: Engine) -> None:
    with engine.connect() as connection:
        differences = compare_metadata(
            MigrationContext.configure(connection), TelemetryBase.metadata
        )

    assert differences == []


def test_identity_and_query_indexes(engine: Engine) -> None:
    inspector = inspect(engine)

    assert {
        (constraint["name"], tuple(constraint["column_names"]))
        for constraint in inspector.get_unique_constraints("string_readings")
    } == {("uq_string_readings_identity", ("observed_at", "source_key", "string_id"))}
    source_record = _index(engine, "string_readings", "uq_string_readings_source_record")
    assert source_record["unique"]
    assert source_record["column_names"] == [
        "observed_at",
        "source_key",
        "source_record_id",
    ]
    assert "IS NOT NULL" in source_record["dialect_options"]["postgresql_where"]

    latest_string = _index(
        engine, "string_readings", "ix_string_readings_string_id_observed_at"
    )
    assert latest_string["column_names"] == ["string_id", "observed_at"]
    assert latest_string["column_sorting"] == {"observed_at": ("desc",)}
    cycle = _index(engine, "string_readings", "ix_string_readings_ingestion_cycle_id")
    assert cycle["column_names"] == ["ingestion_cycle_id"]

    assert inspector.get_pk_constraint("inverter_readings")["constrained_columns"] == [
        "observed_at",
        "source_key",
        "inverter_id",
    ]
    assert inspector.get_pk_constraint("environment_readings")[
        "constrained_columns"
    ] == ["observed_at", "source_key", "plant_id"]
    latest_environment = _index(
        engine, "environment_readings", "ix_environment_readings_plant_id_observed_at"
    )
    assert latest_environment["column_names"] == ["plant_id", "observed_at"]
    assert latest_environment["column_sorting"] == {"observed_at": ("desc",)}

    assert inspector.get_pk_constraint("plant_readings")["constrained_columns"] == [
        "observed_at",
        "source_key",
        "plant_id",
    ]


def test_upgrade_fails_clearly_without_timescaledb(
    telemetry_alembic_config: Config, engine: Engine
) -> None:
    command.downgrade(telemetry_alembic_config, "base")
    assert _tables(engine) == set()
    with engine.begin() as connection:
        connection.execute(text("DROP EXTENSION timescaledb"))
    try:
        with pytest.raises(RuntimeError, match="TimescaleDB extension is not installed"):
            command.upgrade(telemetry_alembic_config, "head")
        assert _tables(engine) == set()
    finally:
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
        # Pooled backends keep the dropped extension's catalog OIDs cached.
        get_telemetry_engine().dispose()

    command.upgrade(telemetry_alembic_config, "head")
    assert _hypertables(engine) == {table: "observed_at" for table in TELEMETRY_TABLES}
