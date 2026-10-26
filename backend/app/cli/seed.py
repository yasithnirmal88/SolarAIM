from dataclasses import dataclass

from argon2 import PasswordHasher
from sqlalchemy.orm import Session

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
from app.models.application.assets import Inverter, Panel, Plant, SolarString
from app.models.application.user import User
from app.repositories.assets import AssetRepository
from app.repositories.configuration import ConfigurationRepository
from app.repositories.roles import RoleRepository
from app.repositories.users import UserRepository
from app.services.auth.roles import ROLE_ADMINISTRATOR, ensure_fixed_roles
from app.services.ingestion.normalization import (
    INGESTION_CATEGORY,
    INVERTER_STATUS_MAP_KEY,
    default_inverter_status_map,
)

_hasher = PasswordHasher()


class SeedError(Exception):
    """Seed input that must not be written."""


@dataclass(frozen=True)
class SeedSummary:
    plants_created: int
    inverters_created: int
    strings_created: int
    panels_created: int
    users_created: int


def seed_demo(session: Session, password: str) -> SeedSummary:
    if password.strip() == "":
        raise SeedError("SEED_MASTER_PASSWORD is required")

    assets = AssetRepository(session)
    plant, plants_created = _ensure_plant(assets)
    inverters_created = 0
    strings_created = 0
    panels_created = 0
    for inverter_code in INVERTER_CODES:
        inverter, created_inverter = _ensure_inverter(assets, plant, inverter_code)
        inverters_created += created_inverter
        for input_index in range(1, STRINGS_PER_INVERTER + 1):
            solar_string, created_string = _ensure_string(
                assets, inverter, input_index
            )
            strings_created += created_string
            panels_created += _ensure_panels(assets, solar_string)

    ensure_fixed_roles(session)
    users = UserRepository(session)
    users_created = _ensure_master_user(users, password)
    master = users.get_by_username(MASTER_USERNAME)
    roles = RoleRepository(session)
    if master is not None and roles.name_for_user(master.id) is None:
        roles.assign(master.id, ROLE_ADMINISTRATOR)
    _ensure_inverter_status_map(session)
    return SeedSummary(
        plants_created=plants_created,
        inverters_created=inverters_created,
        strings_created=strings_created,
        panels_created=panels_created,
        users_created=users_created,
    )


def _ensure_plant(assets: AssetRepository) -> tuple[Plant, int]:
    existing = assets.get_plant_by_code(PLANT_CODE)
    if existing is not None:
        return existing, 0
    plant = assets.add_plant(
        Plant(
            id=stable_id(PLANT_CODE),
            code=PLANT_CODE,
            name=PLANT_NAME,
            timezone=PLANT_TIMEZONE,
            active=True,
            source_key=SOURCE_KEY,
            source_asset_id=PLANT_CODE,
        )
    )
    return plant, 1


def _ensure_inverter(
    assets: AssetRepository, plant: Plant, code: str
) -> tuple[Inverter, int]:
    existing = assets.get_inverter_by_code(plant.id, code)
    if existing is not None:
        return existing, 0
    inverter = assets.add_inverter(
        Inverter(
            id=stable_id(code),
            plant_id=plant.id,
            code=code,
            name=code,
            logger_code=LOGGER_CODE,
            active=True,
            source_key=SOURCE_KEY,
            source_asset_id=code,
        )
    )
    return inverter, 1


def _ensure_string(
    assets: AssetRepository, inverter: Inverter, input_index: int
) -> tuple[SolarString, int]:
    code = string_code(inverter.code, input_index)
    existing = assets.get_string_by_code(inverter.id, code)
    if existing is not None:
        return existing, 0
    solar_string = assets.add_string(
        SolarString(
            id=stable_id(code),
            inverter_id=inverter.id,
            code=code,
            name=f"PV{input_index}",
            input_index=input_index,
            mppt_group=mppt_group(input_index),
            monitored=True,
            active=True,
            source_key=SOURCE_KEY,
            source_asset_id=string_source_asset_id(inverter.code, input_index),
        )
    )
    return solar_string, 1


def _ensure_panels(assets: AssetRepository, solar_string: SolarString) -> int:
    created = 0
    for position in range(1, PANELS_PER_STRING + 1):
        code = panel_code(solar_string.code, position)
        if assets.get_panel_by_code(solar_string.id, code) is not None:
            continue
        assets.add_panel(
            Panel(
                id=stable_id(code),
                string_id=solar_string.id,
                code=code,
                position=position,
                active=True,
            )
        )
        created += 1
    return created


def _ensure_inverter_status_map(session: Session) -> None:
    configuration = ConfigurationRepository(session)
    if configuration.get(INGESTION_CATEGORY, INVERTER_STATUS_MAP_KEY) is not None:
        return
    configuration.upsert(
        INGESTION_CATEGORY,
        INVERTER_STATUS_MAP_KEY,
        default_inverter_status_map(),
    )


def _ensure_master_user(users: UserRepository, password: str) -> int:
    if users.get_by_username(MASTER_USERNAME) is not None:
        return 0
    users.add(
        User(
            id=user_id(MASTER_USERNAME),
            username=MASTER_USERNAME,
            email=None,
            password_hash=_hasher.hash(password),
            active=True,
        )
    )
    return 1
