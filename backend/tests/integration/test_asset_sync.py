from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.catalog import (
    LOGGER_CODE,
    PLANT_CODE,
    PLANT_NAME,
    PLANT_TIMEZONE,
    SOURCE_KEY,
    mppt_group,
    stable_id,
    string_code,
    string_source_asset_id,
)
from app.cli.seed import seed_demo
from app.models.application.assets import Inverter, Panel, Plant, SolarString
from app.repositories.assets import AssetRepository
from app.services.assets.service import AssetSyncResult, AssetSyncService
from app.sources.dto import SourceAsset
from app.sources.fake import FakeSourceClient

_INVERTER_CODE = "mdb1-inverter-01"
_INVERTER_SOURCE_ID = "BN2531044120"
_RENAMED = "Renamed Inverter"


class _RenamedSource(FakeSourceClient):
    def fetch_assets(self) -> list[SourceAsset]:
        assets = super().fetch_assets()
        return [
            asset.model_copy(update={"name": _RENAMED})
            if asset.source_asset_id == _INVERTER_SOURCE_ID
            else asset
            for asset in assets
        ]


def test_first_sync_creates_second_is_unchanged_and_rename_updates_name_only(
    application_session: Session,
) -> None:
    service = AssetSyncService(application_session, FakeSourceClient())

    first = service.sync("fake")

    assert first == AssetSyncResult(created=5, updated=0, unchanged=0)
    plant = _plant(application_session)
    inverter = _inverter(application_session, plant)
    strings = _strings(application_session, inverter)
    assert plant.id == stable_id(PLANT_CODE)
    assert plant.name == PLANT_NAME
    assert plant.timezone == PLANT_TIMEZONE
    assert plant.source_key == "fake"
    assert plant.source_asset_id == PLANT_CODE
    assert inverter.id == stable_id(_INVERTER_CODE)
    assert inverter.name == "MDB1 - Inverter-01"
    assert inverter.logger_code == LOGGER_CODE
    assert inverter.source_asset_id == _INVERTER_SOURCE_ID
    assert [row.code for row in strings] == [
        string_code(_INVERTER_CODE, index) for index in (1, 2, 5)
    ]
    for row, index in zip(strings, (1, 2, 5), strict=True):
        assert row.id == stable_id(row.code)
        assert row.input_index == index
        assert row.mppt_group == mppt_group(index)
        assert row.source_asset_id == f"{_INVERTER_SOURCE_ID}:PV{index}"
    assert [row.monitored for row in strings] == [True, True, False]
    assert _count(application_session, Panel) == 0

    assert service.sync("fake") == AssetSyncResult(
        created=0, updated=0, unchanged=5
    )

    kept = {
        "id": inverter.id,
        "plant_id": inverter.plant_id,
        "code": inverter.code,
        "logger_code": inverter.logger_code,
        "source_key": inverter.source_key,
        "source_asset_id": inverter.source_asset_id,
    }
    monitored = {row.id: row.monitored for row in strings}
    inverter.active = False
    application_session.flush()

    renamed = AssetSyncService(application_session, _RenamedSource()).sync("fake")

    application_session.refresh(inverter)
    assert renamed == AssetSyncResult(created=0, updated=1, unchanged=4)
    assert inverter.name == _RENAMED
    assert inverter.active is False
    for field, value in kept.items():
        assert getattr(inverter, field) == value
    for row in strings:
        application_session.refresh(row)
        assert row.monitored is monitored[row.id]
        assert row.name == f"PV{row.input_index}"
    assert _count(application_session, Plant) == 1
    assert _count(application_session, Inverter) == 1
    assert _count(application_session, SolarString) == 3
    assert _count(application_session, Panel) == 0


def test_seeded_code_keeps_monitored_and_uuid_while_gaining_source_id(
    application_session: Session,
) -> None:
    seed_demo(application_session, "test-master-password")
    assets = AssetRepository(application_session)
    plant = assets.get_plant_by_code(PLANT_CODE)
    assert plant is not None
    inverter = assets.get_inverter_by_code(plant.id, _INVERTER_CODE)
    other = assets.get_inverter_by_code(plant.id, "mdb1-inverter-02")
    assert inverter is not None
    assert other is not None
    pv5_code = string_code(_INVERTER_CODE, 5)
    pv5 = assets.get_string_by_code(inverter.id, pv5_code)
    pv3 = assets.get_string_by_code(inverter.id, string_code(_INVERTER_CODE, 3))
    assert pv5 is not None
    assert pv3 is not None
    pv5_id = pv5.id
    assert pv5_id == stable_id(pv5_code)
    assert pv5.monitored is True
    assert pv5.source_asset_id == string_source_asset_id(_INVERTER_CODE, 5)

    result = AssetSyncService(application_session, FakeSourceClient()).sync("fake")

    assert result == AssetSyncResult(created=0, updated=5, unchanged=0)
    application_session.refresh(plant)
    application_session.refresh(inverter)
    application_session.refresh(other)
    application_session.refresh(pv5)
    application_session.refresh(pv3)
    assert plant.id == stable_id(PLANT_CODE)
    assert plant.timezone == PLANT_TIMEZONE
    assert plant.name == PLANT_NAME
    assert plant.source_key == "fake"
    assert plant.source_asset_id == PLANT_CODE
    assert inverter.id == stable_id(_INVERTER_CODE)
    assert inverter.code == _INVERTER_CODE
    assert inverter.name == "MDB1 - Inverter-01"
    assert inverter.logger_code == LOGGER_CODE
    assert inverter.source_key == "fake"
    assert inverter.source_asset_id == _INVERTER_SOURCE_ID
    assert other.id == stable_id("mdb1-inverter-02")
    assert other.source_key == SOURCE_KEY
    assert other.source_asset_id == "mdb1-inverter-02"
    assert other.name == "mdb1-inverter-02"
    assert pv5.id == pv5_id
    assert pv5.monitored is True
    assert pv5.code == pv5_code
    assert pv5.input_index == 5
    assert pv5.mppt_group == mppt_group(5)
    assert pv5.source_key == "fake"
    assert pv5.source_asset_id == f"{_INVERTER_SOURCE_ID}:PV5"
    assert assets.get_string_by_source("fake", f"{_INVERTER_SOURCE_ID}:PV5") is pv5
    assert pv3.monitored is True
    assert pv3.source_key == SOURCE_KEY
    assert pv3.source_asset_id == string_source_asset_id(_INVERTER_CODE, 3)
    assert _count(application_session, Inverter) == 2
    assert _count(application_session, SolarString) == 56
    assert _count(application_session, Panel) == 112

    assert AssetSyncService(application_session, FakeSourceClient()).sync(
        "fake"
    ) == AssetSyncResult(created=0, updated=0, unchanged=5)


def _plant(session: Session) -> Plant:
    plant = session.scalar(select(Plant))
    assert plant is not None
    return plant


def _inverter(session: Session, plant: Plant) -> Inverter:
    inverter = session.scalar(
        select(Inverter).where(Inverter.plant_id == plant.id)
    )
    assert inverter is not None
    return inverter


def _strings(session: Session, inverter: Inverter) -> list[SolarString]:
    return list(
        session.scalars(
            select(SolarString)
            .where(SolarString.inverter_id == inverter.id)
            .order_by(SolarString.input_index)
        )
    )


def _count(session: Session, model: type[object]) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)
