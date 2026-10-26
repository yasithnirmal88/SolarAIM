from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

import app.models.application  # noqa: F401
from app.database.application import get_application_engine
from app.database.base import ApplicationBase

APPLICATION_TABLES = {
    "plants",
    "inverters",
    "strings",
    "panels",
    "ingestion_cycles",
    "baseline_profiles",
    "anomaly_evaluations",
    "anomaly_confirmation_states",
    "alerts",
    "maintenance_tasks",
    "users",
    "roles",
    "user_roles",
    "system_configuration",
    "audit_records",
    "asset_source_mappings",
    "notification_history",
}


@pytest.fixture
def engine(application_database: None) -> Engine:
    return get_application_engine()


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def _unique_column_sets(engine: Engine, table: str) -> set[tuple[str, ...]]:
    inspector = inspect(engine)
    constraints = {
        tuple(constraint["column_names"])
        for constraint in inspector.get_unique_constraints(table)
    }
    indexes = {
        tuple(index["column_names"])
        for index in inspector.get_indexes(table)
        if index["unique"]
    }
    return constraints | indexes


def _index(engine: Engine, table: str, name: str) -> dict[str, Any]:
    indexes = {index["name"]: index for index in inspect(engine).get_indexes(table)}
    return dict(indexes[name])


def _check_names(engine: Engine, table: str) -> set[str]:
    return {
        constraint["name"]
        for constraint in inspect(engine).get_check_constraints(table)
    }


def _foreign_keys(engine: Engine, table: str) -> set[tuple[str, str]]:
    return {
        (fk["constrained_columns"][0], fk["referred_table"])
        for fk in inspect(engine).get_foreign_keys(table)
    }


def test_upgrade_from_empty_creates_every_table(
    application_alembic_config: Config, engine: Engine
) -> None:
    command.downgrade(application_alembic_config, "base")
    assert _tables(engine) == set()

    command.upgrade(application_alembic_config, "head")

    assert _tables(engine) == APPLICATION_TABLES


def test_head_matches_models(engine: Engine) -> None:
    with engine.connect() as connection:
        differences = compare_metadata(
            MigrationContext.configure(connection), ApplicationBase.metadata
        )

    assert differences == []


def test_asset_hierarchy_constraints(engine: Engine) -> None:
    assert ("code",) in _unique_column_sets(engine, "plants")
    assert ("plant_id", "code") in _unique_column_sets(engine, "inverters")
    assert ("inverter_id", "code") in _unique_column_sets(engine, "strings")
    assert {("string_id", "code"), ("string_id", "position")} <= _unique_column_sets(
        engine, "panels"
    )
    assert _foreign_keys(engine, "inverters") == {("plant_id", "plants")}
    assert _foreign_keys(engine, "strings") == {("inverter_id", "inverters")}
    assert _foreign_keys(engine, "panels") == {("string_id", "strings")}
    assert {
        ("source_key", "source_asset_id"),
        ("asset_type", "asset_id", "source_key"),
    } <= _unique_column_sets(engine, "asset_source_mappings")
    assert "ck_asset_source_mappings_asset_type" in _check_names(
        engine, "asset_source_mappings"
    )
    assert _foreign_keys(engine, "asset_source_mappings") == set()

    for table in ("plants", "inverters", "strings"):
        mapping = _index(engine, table, f"uq_{table}_source_mapping")
        assert mapping["unique"]
        assert mapping["column_names"] == ["source_key", "source_asset_id"]
        assert "IS NOT NULL" in mapping["dialect_options"]["postgresql_where"]


def test_detection_and_alert_constraints(engine: Engine) -> None:
    assert (
        "string_id",
        "irradiance_bucket",
        "hour_of_day_local",
        "month",
        "version",
    ) in _unique_column_sets(engine, "baseline_profiles")
    assert ("string_id", "fingerprint") in _unique_column_sets(
        engine, "anomaly_confirmation_states"
    )

    assert ("string_id", "cycle_id") in _unique_column_sets(
        engine, "anomaly_evaluations"
    )
    columns = {
        column["name"]: column
        for column in inspect(engine).get_columns("anomaly_evaluations")
    }
    assert columns["context_json"]["nullable"]

    active_alert = _index(engine, "alerts", "uq_alerts_active_string_fingerprint")
    assert active_alert["unique"]
    assert active_alert["column_names"] == ["string_id", "fingerprint"]
    assert "open" in active_alert["dialect_options"]["postgresql_where"]
    assert "acknowledged" in active_alert["dialect_options"]["postgresql_where"]

    assert _foreign_keys(engine, "maintenance_tasks") == {("alert_id", "alerts")}


def test_domain_check_constraints(engine: Engine) -> None:
    assert "ck_ingestion_cycles_status" in _check_names(engine, "ingestion_cycles")
    assert "ck_anomaly_evaluations_outcome" in _check_names(
        engine, "anomaly_evaluations"
    )
    assert {
        "ck_anomaly_confirmation_states_state",
        "ck_anomaly_confirmation_states_consecutive_count_non_negative",
    } <= _check_names(engine, "anomaly_confirmation_states")
    assert {"ck_alerts_status", "ck_alerts_severity"} <= _check_names(
        engine, "alerts"
    )
    assert "ck_maintenance_tasks_status" in _check_names(engine, "maintenance_tasks")


def test_notification_history_constraints(engine: Engine) -> None:
    assert _foreign_keys(engine, "notification_history") == {
        ("alert_id", "alerts")
    }
    assert {
        "ck_notification_history_channel",
        "ck_notification_history_status",
        "ck_notification_history_attempts_non_negative",
    } <= _check_names(engine, "notification_history")
    pending = _index(engine, "notification_history", "ix_notification_history_pending")
    assert pending["column_names"] == ["created_at"]
    assert "pending" in str(pending["dialect_options"]["postgresql_where"])
    alert_index = _index(
        engine, "notification_history", "ix_notification_history_alert_id"
    )
    assert alert_index["column_names"] == ["alert_id"]


def test_user_and_configuration_constraints(engine: Engine) -> None:
    assert {("username",), ("email",)} <= _unique_column_sets(engine, "users")
    assert ("category", "key") in _unique_column_sets(engine, "system_configuration")
    assert _foreign_keys(engine, "audit_records") == {("user_id", "users")}
    assert ("name",) in _unique_column_sets(engine, "roles")
    assert "ck_roles_name" in _check_names(engine, "roles")
    assert _foreign_keys(engine, "user_roles") == {
        ("user_id", "users"),
        ("role_id", "roles"),
    }
    assert inspect(engine).get_pk_constraint("user_roles")["constrained_columns"] == [
        "user_id"
    ]


def test_downgrade_to_base_and_back(
    application_alembic_config: Config, engine: Engine
) -> None:
    command.downgrade(application_alembic_config, "base")
    assert _tables(engine) == set()

    command.upgrade(application_alembic_config, "head")
    assert _tables(engine) == APPLICATION_TABLES
