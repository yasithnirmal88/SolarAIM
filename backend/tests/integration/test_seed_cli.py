import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.cli.__main__ import main
from app.cli.catalog import (
    INVERTER_CODES,
    LOGGER_CODE,
    MASTER_USERNAME,
    PANELS_PER_STRING,
    PLANT_CODE,
    PLANT_NAME,
    PLANT_TIMEZONE,
    SOURCE_KEY,
    STRINGS_PER_INVERTER,
    mppt_group,
    panel_code,
    stable_id,
    string_code,
    string_source_asset_id,
    user_id,
)
from app.database.base import ApplicationBase
from app.models.application.alert import Alert
from app.models.application.anomaly import AnomalyConfirmationState, AnomalyEvaluation
from app.models.application.assets import Inverter, Panel, Plant, SolarString
from app.models.application.audit import AuditRecord
from app.models.application.baseline import BaselineProfile
from app.models.application.configuration import SystemConfiguration
from app.models.application.ingestion import IngestionCycle
from app.models.application.maintenance import MaintenanceTask
from app.models.application.user import User
from app.services.ingestion.normalization import (
    INGESTION_CATEGORY,
    INVERTER_STATUS_MAP_KEY,
    default_inverter_status_map,
)

_FIRST_RUN = (
    "plants_created=1 inverters_created=2 strings_created=56 "
    "panels_created=112 users_created=1"
)
_SECOND_RUN = (
    "plants_created=0 inverters_created=0 strings_created=0 "
    "panels_created=0 users_created=0"
)
_UNTOUCHED = (
    IngestionCycle,
    BaselineProfile,
    AnomalyEvaluation,
    AnomalyConfirmationState,
    Alert,
    MaintenanceTask,
    AuditRecord,
)


def test_seed_counts_stable_ids_rerun_and_argon2_password(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    password = "test-master-password"
    monkeypatch.setenv("SEED_MASTER_PASSWORD", password)
    _truncate(committed_application_sessions)

    code = main(["seed"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == _FIRST_RUN

    with committed_application_sessions() as session:
        _assert_hierarchy(session, password)
        user = session.scalar(select(User).where(User.username == MASTER_USERNAME))
        assert user is not None
        user.password_hash = "replaced-hash"
        status_map = session.scalars(select(SystemConfiguration)).one()
        status_map.value_json = {"offline": "fault"}
        session.commit()

    monkeypatch.setenv("SEED_MASTER_PASSWORD", "a-different-password")
    code = main(["seed"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == _SECOND_RUN

    with committed_application_sessions() as session:
        assert _count(session, Plant) == 1
        assert _count(session, Inverter) == len(INVERTER_CODES)
        expected_strings = len(INVERTER_CODES) * STRINGS_PER_INVERTER
        assert _count(session, SolarString) == expected_strings
        assert _count(session, Panel) == expected_strings * PANELS_PER_STRING
        assert _count(session, User) == 1
        user = session.scalar(select(User).where(User.username == MASTER_USERNAME))
        assert user is not None
        assert user.id == user_id(MASTER_USERNAME)
        assert user.password_hash == "replaced-hash"
        status_map = session.scalars(select(SystemConfiguration)).one()
        assert status_map.category == INGESTION_CATEGORY
        assert status_map.key == INVERTER_STATUS_MAP_KEY
        assert status_map.value_json == {"offline": "fault"}
        for model in _UNTOUCHED:
            assert _count(session, model) == 0


def _assert_hierarchy(session: Session, password: str) -> None:
    plant = session.scalar(select(Plant))
    assert plant is not None
    assert plant.id == stable_id(PLANT_CODE)
    assert plant.code == PLANT_CODE
    assert plant.name == PLANT_NAME
    assert plant.timezone == PLANT_TIMEZONE
    assert plant.source_key == SOURCE_KEY
    assert plant.source_asset_id == PLANT_CODE

    inverters = list(session.scalars(select(Inverter).order_by(Inverter.code)))
    assert [inverter.code for inverter in inverters] == list(INVERTER_CODES)
    for inverter in inverters:
        assert inverter.id == stable_id(inverter.code)
        assert inverter.plant_id == plant.id
        assert inverter.logger_code == LOGGER_CODE
        assert inverter.source_key == SOURCE_KEY
        assert inverter.source_asset_id == inverter.code
        strings = list(
            session.scalars(
                select(SolarString)
                .where(SolarString.inverter_id == inverter.id)
                .order_by(SolarString.input_index)
            )
        )
        assert len(strings) == STRINGS_PER_INVERTER
        for index, solar_string in enumerate(strings, start=1):
            code = string_code(inverter.code, index)
            assert solar_string.id == stable_id(code)
            assert solar_string.code == code
            assert solar_string.input_index == index
            assert solar_string.mppt_group == mppt_group(index)
            assert solar_string.monitored is True
            assert solar_string.source_key == SOURCE_KEY
            assert solar_string.source_asset_id == string_source_asset_id(
                inverter.code, index
            )
            panels = list(
                session.scalars(
                    select(Panel)
                    .where(Panel.string_id == solar_string.id)
                    .order_by(Panel.position)
                )
            )
            assert [panel.position for panel in panels] == [1, 2]
            for panel in panels:
                assert panel.code == panel_code(code, panel.position)
                assert panel.id == stable_id(panel.code)

    status_map = session.scalars(select(SystemConfiguration)).one()
    assert status_map.category == INGESTION_CATEGORY
    assert status_map.key == INVERTER_STATUS_MAP_KEY
    assert status_map.value_json == default_inverter_status_map()

    user = session.scalar(select(User))
    assert user is not None
    assert user.id == user_id(MASTER_USERNAME)
    assert user.username == MASTER_USERNAME
    assert user.password_hash.startswith("$argon2")
    assert password not in user.password_hash
    PasswordHasher().verify(user.password_hash, password)
    for model in _UNTOUCHED:
        assert _count(session, model) == 0


def _count(session: Session, model: type[object]) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _truncate(factory: sessionmaker[Session]) -> None:
    tables = ", ".join(table.name for table in ApplicationBase.metadata.sorted_tables)
    with factory() as session:
        session.execute(text(f"TRUNCATE {tables} CASCADE"))
        session.commit()
