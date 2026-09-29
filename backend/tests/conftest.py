import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

import app.models.application  # noqa: F401  registers every table on the metadata
from app.database.application import get_application_session_factory
from app.database.base import ApplicationBase
from app.database.telemetry import get_telemetry_session_factory

_BACKEND_DIR = Path(__file__).resolve().parents[1]

# Compose publishes 5432 unless infra/.env sets POSTGRES_PORT.
_DEFAULT_PORT = "5432"


def _database_port() -> str:
    port = os.environ.get("POSTGRES_PORT")
    if port:
        return port
    env_file = Path(__file__).resolve().parents[2] / "infra" / ".env"
    if not env_file.is_file():
        return _DEFAULT_PORT
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() == "POSTGRES_PORT" and value.strip():
            return value.strip()
    return _DEFAULT_PORT


_PORT = _database_port()
APPLICATION_DATABASE_URL = (
    "postgresql+psycopg://solaraim:solaraim@localhost:"
    f"{_PORT}/solaraim_app_test"
)
TELEMETRY_DATABASE_URL = (
    "postgresql+psycopg://solaraim:solaraim@localhost:"
    f"{_PORT}/solaraim_telemetry_test"
)

os.environ["APPLICATION_DATABASE_URL"] = APPLICATION_DATABASE_URL
os.environ["TELEMETRY_DATABASE_URL"] = TELEMETRY_DATABASE_URL
os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
os.environ.setdefault("SEED_MASTER_PASSWORD", "test-master-password")


@pytest.fixture(scope="session")
def application_alembic_config() -> Config:
    return Config(str(_BACKEND_DIR / "alembic.app.ini"))


@pytest.fixture(scope="session")
def application_database(application_alembic_config: Config) -> None:
    command.upgrade(application_alembic_config, "head")


@pytest.fixture(scope="session")
def telemetry_alembic_config() -> Config:
    return Config(str(_BACKEND_DIR / "alembic.telemetry.ini"))


@pytest.fixture(scope="session")
def telemetry_database(telemetry_alembic_config: Config) -> None:
    command.upgrade(telemetry_alembic_config, "head")


@pytest.fixture
def application_session(application_database: None) -> Iterator[Session]:
    session = get_application_session_factory()()
    try:
        yield session
    finally:
        try:
            session.rollback()
        finally:
            session.close()


@pytest.fixture
def committed_application_sessions(
    application_database: None,
) -> Iterator[sessionmaker[Session]]:
    """Session factory for tests that must commit; empties every table afterwards."""
    factory = get_application_session_factory()
    yield factory
    tables = ", ".join(table.name for table in ApplicationBase.metadata.sorted_tables)
    with factory() as session:
        session.execute(text(f"TRUNCATE {tables} CASCADE"))
        session.commit()


@pytest.fixture
def telemetry_session(telemetry_database: None) -> Iterator[Session]:
    session = get_telemetry_session_factory()()
    try:
        yield session
    finally:
        try:
            session.rollback()
        finally:
            session.close()
