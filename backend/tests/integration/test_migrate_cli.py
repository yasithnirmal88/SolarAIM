from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.cli.__main__ import main
from app.database.application import get_application_engine
from app.database.telemetry import get_telemetry_engine


def test_migrate_upgrades_both_stores_to_head(
    application_alembic_config: Config, telemetry_database: None
) -> None:
    command.downgrade(application_alembic_config, "base")

    assert main(["migrate"]) == 0

    with get_application_engine().connect() as connection:
        application_revision = connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )
    assert application_revision == "0006"

    with get_telemetry_engine().connect() as connection:
        telemetry_revision = connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )
    assert telemetry_revision == "0002"
