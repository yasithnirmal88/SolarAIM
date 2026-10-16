"""Asset sync from a source, and read-side asset queries for the API.

Reconcile source assets into the plant hierarchy.

Lookup is ``(source_key, source_asset_id)``, then ``code`` under the parent.
A code match adopts that source mapping and may update ``name``. ``monitored``
is taken from ``monitored_hint`` only when a string row is created. Sync does
not create panels, and assets the source does not mention are left in place.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.cli.catalog import mppt_group, stable_id
from app.core.errors import NotFoundError
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.ingestion import IngestionCycle
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.ingestion_cycles import IngestionCycleRepository
from app.services.audit.service import AuditService
from app.sources.base import ExternalSourceClient
from app.sources.dto import SourceAsset

_Outcome = Literal["created", "updated", "unchanged"]
_KIND_RANK = {"plant": 0, "inverter": 1, "string": 2}
_PV_NUMBER = re.compile(r"-pv(\d+)$", re.IGNORECASE)
_Row = Plant | Inverter | SolarString


class AssetSyncError(Exception):
    """A source asset cannot be reconciled into the hierarchy."""


@dataclass(frozen=True)
class AssetSyncResult:
    created: int
    updated: int
    unchanged: int


class AssetSyncService:
    def __init__(self, session: Session, source: ExternalSourceClient) -> None:
        self._session = session
        self._assets = AssetRepository(session)
        self._source = source

    def sync(self, source_key: str) -> AssetSyncResult:
        counts = {"created": 0, "updated": 0, "unchanged": 0}
        for asset in _for_source(self._source.fetch_assets(), source_key):
            counts[self._sync_asset(asset)] += 1
        return AssetSyncResult(
            created=counts["created"],
            updated=counts["updated"],
            unchanged=counts["unchanged"],
        )

    def _sync_asset(self, asset: SourceAsset) -> _Outcome:
        if asset.kind == "plant":
            return self._sync_plant(asset)
        if asset.kind == "inverter":
            return self._sync_inverter(asset)
        return self._sync_string(asset)

    def _sync_plant(self, asset: SourceAsset) -> _Outcome:
        found = self._assets.get_plant_by_source(
            asset.source_key, asset.source_asset_id
        )
        if found is not None:
            return self._rename(found, asset.name)
        found = self._assets.get_plant_by_code(asset.code)
        if found is not None:
            return self._adopt(found, asset)
        self._assets.add_plant(
            Plant(
                id=stable_id(asset.code),
                code=asset.code,
                name=asset.name,
                timezone=_timezone(asset),
                active=True,
                source_key=asset.source_key,
                source_asset_id=asset.source_asset_id,
            )
        )
        return "created"

    def _sync_inverter(self, asset: SourceAsset) -> _Outcome:
        found = self._assets.get_inverter_by_source(
            asset.source_key, asset.source_asset_id
        )
        if found is not None:
            return self._rename(found, asset.name)
        plant = self._parent_plant(asset)
        found = self._assets.get_inverter_by_code(plant.id, asset.code)
        if found is not None:
            return self._adopt(found, asset)
        self._assets.add_inverter(
            Inverter(
                id=stable_id(asset.code),
                plant_id=plant.id,
                code=asset.code,
                name=asset.name,
                logger_code=_logger_code(asset),
                active=True,
                source_key=asset.source_key,
                source_asset_id=asset.source_asset_id,
            )
        )
        return "created"

    def _sync_string(self, asset: SourceAsset) -> _Outcome:
        found = self._assets.get_string_by_source(
            asset.source_key, asset.source_asset_id
        )
        if found is not None:
            return self._rename(found, asset.name)
        inverter = self._parent_inverter(asset)
        found = self._assets.get_string_by_code(inverter.id, asset.code)
        if found is not None:
            return self._adopt(found, asset)
        input_index = _pv_number(asset.code)
        self._assets.add_string(
            SolarString(
                id=stable_id(asset.code),
                inverter_id=inverter.id,
                code=asset.code,
                name=asset.name,
                input_index=input_index,
                mppt_group=mppt_group(input_index),
                monitored=_monitored(asset),
                active=True,
                source_key=asset.source_key,
                source_asset_id=asset.source_asset_id,
            )
        )
        return "created"

    def _parent_plant(self, asset: SourceAsset) -> Plant:
        parent_id = asset.parent_source_asset_id
        if parent_id is None:
            raise AssetSyncError(f"inverter {asset.code} has no parent plant")
        plant = self._assets.get_plant_by_source(asset.source_key, parent_id)
        if plant is None:
            raise AssetSyncError(f"parent plant {parent_id} does not exist")
        return plant

    def _parent_inverter(self, asset: SourceAsset) -> Inverter:
        parent_id = asset.parent_source_asset_id
        if parent_id is None:
            raise AssetSyncError(f"string {asset.code} has no parent inverter")
        inverter = self._assets.get_inverter_by_source(asset.source_key, parent_id)
        if inverter is None:
            raise AssetSyncError(f"parent inverter {parent_id} does not exist")
        return inverter

    def _rename(self, row: _Row, name: str) -> _Outcome:
        if row.name == name:
            return "unchanged"
        row.name = name
        self._session.flush()
        return "updated"

    def _adopt(self, row: _Row, asset: SourceAsset) -> _Outcome:
        changed = False
        if row.source_key != asset.source_key:
            row.source_key = asset.source_key
            changed = True
        if row.source_asset_id != asset.source_asset_id:
            row.source_asset_id = asset.source_asset_id
            changed = True
        if row.name != asset.name:
            row.name = asset.name
            changed = True
        if not changed:
            return "unchanged"
        self._session.flush()
        return "updated"


def _for_source(assets: list[SourceAsset], source_key: str) -> list[SourceAsset]:
    selected = [asset for asset in assets if asset.source_key == source_key]
    return sorted(selected, key=lambda asset: _KIND_RANK[asset.kind])


def _timezone(asset: SourceAsset) -> str:
    timezone = asset.extra.get("timezone", "").strip()
    if timezone == "":
        raise AssetSyncError(f"plant {asset.code} has no timezone")
    return timezone


def _logger_code(asset: SourceAsset) -> str | None:
    code = asset.extra.get("logger_code", "").strip()
    if code == "":
        return None
    return code


def _pv_number(code: str) -> int:
    match = _PV_NUMBER.search(code)
    if match is None:
        raise AssetSyncError(f"string code {code} has no PV number")
    return int(match.group(1))


def _monitored(asset: SourceAsset) -> bool:
    if asset.monitored_hint is None:
        return True
    return asset.monitored_hint


@dataclass(frozen=True)
class PlantDetail:
    plant: Plant
    string_count: int
    monitored_count: int
    open_alert_count: int
    last_cycle: IngestionCycle | None


class AssetService:
    """Plant, inverter, and string reads, plus the monitored toggle."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._assets = AssetRepository(session)
        self._alerts = AlertRepository(session)
        self._cycles = IngestionCycleRepository(session)
        self._audit = AuditService(session)

    def list_plants(self) -> list[Plant]:
        return self._assets.list_plants()

    def get_plant(self, plant_id: uuid.UUID) -> PlantDetail:
        plant = self._require_plant(plant_id)
        strings = self._assets.list_strings_for_plant(plant_id)
        source_key = plant.source_key
        last_cycle = (
            None
            if source_key is None
            else self._cycles.latest_for_source(source_key)
        )
        return PlantDetail(
            plant=plant,
            string_count=len(strings),
            monitored_count=sum(1 for row in strings if row.monitored),
            open_alert_count=self._alerts.count_active_for_strings(
                [row.id for row in strings]
            ),
            last_cycle=last_cycle,
        )

    def list_inverters(self, plant_id: uuid.UUID) -> list[Inverter]:
        self._require_plant(plant_id)
        return self._assets.list_inverters(plant_id)

    def get_inverter(self, inverter_id: uuid.UUID) -> Inverter:
        inverter = self._assets.get_inverter(inverter_id)
        if inverter is None:
            raise NotFoundError(f"inverter {inverter_id} does not exist")
        return inverter

    def list_strings(self, inverter_id: uuid.UUID) -> list[SolarString]:
        self.get_inverter(inverter_id)
        return self._assets.list_strings(inverter_id)

    def get_string(self, string_id: uuid.UUID) -> SolarString:
        solar_string = self._assets.get_string(string_id)
        if solar_string is None:
            raise NotFoundError(f"string {string_id} does not exist")
        return solar_string

    def set_string_monitored(
        self, string_id: uuid.UUID, monitored: bool, user_id: uuid.UUID
    ) -> SolarString:
        solar_string = self.get_string(string_id)
        previous = solar_string.monitored
        updated = self._assets.set_string_monitored(string_id, monitored)
        self._audit.record(
            user_id,
            "string.monitored",
            "string",
            str(updated.id),
            {"from_value": previous, "to_value": monitored},
        )
        self._session.commit()
        return updated

    def _require_plant(self, plant_id: uuid.UUID) -> Plant:
        plant = self._assets.get_plant(plant_id)
        if plant is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        return plant
