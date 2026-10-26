import os
from collections.abc import Iterator
from itertools import count
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, text
from sqlalchemy.orm import Session, sessionmaker

import app.models.application  # noqa: F401  registers every table on the metadata
import app.models.telemetry  # noqa: F401  registers every table on the metadata
from app.database.application import get_application_session_factory
from app.database.base import ApplicationBase, TelemetryBase
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.assets import Inverter, Panel, Plant, SolarString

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
# Lifespan starts the scheduler only when this is true. Keep the suite off it.
os.environ["SCHEDULER_ENABLED"] = "false"


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: tests that use the compose databases",
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    marker = pytest.mark.integration
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(marker)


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
    _truncate(ApplicationBase.metadata, factory)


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


def _seed_fixed_roles() -> None:
    from app.services.auth.roles import ensure_fixed_roles

    factory = get_application_session_factory()
    with factory() as session:
        ensure_fixed_roles(session)
        session.commit()


def _truncate(metadata: MetaData, factory: sessionmaker[Session]) -> None:
    tables = ", ".join(table.name for table in metadata.sorted_tables)
    with factory() as session:
        session.execute(text(f"TRUNCATE {tables} CASCADE"))
        session.commit()


@pytest.fixture(autouse=True)
def _truncate_between_tests(request: pytest.FixtureRequest) -> Iterator[None]:
    if request.node.get_closest_marker("integration") is None:
        yield
        return
    request.getfixturevalue("application_database")
    request.getfixturevalue("telemetry_database")
    _truncate(ApplicationBase.metadata, get_application_session_factory())
    _truncate(TelemetryBase.metadata, get_telemetry_session_factory())
    _seed_fixed_roles()
    yield
    _truncate(ApplicationBase.metadata, get_application_session_factory())
    _truncate(TelemetryBase.metadata, get_telemetry_session_factory())


class AssetFactory:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._plants = count(1)
        self._inverters = count(1)
        self._strings = count(1)
        self._panels = count(1)

    def plant(self, **overrides: object) -> Plant:
        number = next(self._plants)
        plant = Plant(
            code=f"plant-{number}",
            name="Vallibel Dolahena - Plant 1",
            timezone="Asia/Colombo",
            active=True,
        )
        _apply(plant, overrides)
        self._session.add(plant)
        self._session.flush()
        return plant

    def inverter(
        self, plant: Plant | None = None, **overrides: object
    ) -> Inverter:
        parent = self.plant() if plant is None else plant
        number = next(self._inverters)
        inverter = Inverter(
            plant_id=parent.id,
            code=f"mdb1-inverter-{number:02d}",
            name=f"Inverter {number}",
            logger_code="mdb1",
            active=True,
        )
        _apply(inverter, overrides)
        self._session.add(inverter)
        self._session.flush()
        return inverter

    def string(
        self, inverter: Inverter | None = None, **overrides: object
    ) -> SolarString:
        parent = self.inverter() if inverter is None else inverter
        number = next(self._strings)
        solar_string = SolarString(
            inverter_id=parent.id,
            code=f"pv{number:02d}",
            name=f"PV{number:02d}",
            input_index=number,
            mppt_group=(number + 3) // 4,
            monitored=True,
            active=True,
        )
        _apply(solar_string, overrides)
        self._session.add(solar_string)
        self._session.flush()
        return solar_string

    def panel(
        self, solar_string: SolarString | None = None, **overrides: object
    ) -> Panel:
        parent = self.string() if solar_string is None else solar_string
        number = next(self._panels)
        panel = Panel(
            string_id=parent.id,
            code=f"panel-{number}",
            position=number,
            active=True,
        )
        _apply(panel, overrides)
        self._session.add(panel)
        self._session.flush()
        return panel


def _apply(row: object, overrides: dict[str, object]) -> None:
    for name, value in overrides.items():
        setattr(row, name, value)


@pytest.fixture
def asset_factory(application_session: Session) -> AssetFactory:
    return AssetFactory(application_session)
