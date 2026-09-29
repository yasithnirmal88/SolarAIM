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

    for engine in (get_application_engine(), get_telemetry_engine()):
        with engine.connect() as connection:
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert revision == "0001"
