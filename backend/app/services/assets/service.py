"""Reconcile source assets into the plant hierarchy.

Lookup is ``(source_key, source_asset_id)``, then ``code`` under the parent.
A code match adopts that source mapping and may update ``name``. ``monitored``
is taken from ``monitored_hint`` only when a string row is created. Sync does
not create panels, and assets the source does not mention are left in place.
"""

import re
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.cli.catalog import mppt_group, stable_id
from app.models.application.assets import Inverter, Plant, SolarString
from app.repositories.assets import AssetRepository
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
