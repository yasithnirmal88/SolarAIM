from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.models.application  # noqa: F401  registers every table
from app.core.config import get_settings
from app.database.base import ApplicationBase

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = ApplicationBase.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().application_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(
        get_settings().application_database_url,
        poolclass=pool.NullPool,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
