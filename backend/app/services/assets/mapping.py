"""Match a source catalog onto existing assets without writing them.

Walk ``fetch_assets()`` for that client. An inverter or string is unmatched
until its parent resolves, through a confirmed mapping or the source columns.
Prefer the asset with the same code under that parent. Otherwise one asset
under that parent with the same name. Zero or several name matches are
unmatched. Nothing is created, and ``monitored``, ``code``, ``name``, and the
source columns stay as they are.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import DomainError, NotFoundError, ValidationError
from app.models.application.assets import (
    AssetSourceMapping,
    Inverter,
    Plant,
    SolarString,
)
from app.repositories.assets import AssetRepository
from app.sources.base import ExternalSourceClient
from app.sources.dto import SourceAsset

_ASSET_TYPES = frozenset({"plant", "inverter", "string"})
_KIND_RANK = {"plant": 0, "inverter": 1, "string": 2}
_Row = Plant | Inverter | SolarString


class MappingConflictError(DomainError):
    """That source id is taken, or the asset already has that source key."""


@dataclass(frozen=True)
class MappingProposal:
    asset_type: str
    asset_id: uuid.UUID
    source_key: str
    source_asset_id: str
    code: str


@dataclass(frozen=True)
class UnmatchedSourceAsset:
    asset_type: str
    source_key: str
    source_asset_id: str
    code: str


@dataclass(frozen=True)
class MappingDryRun:
    proposed: tuple[MappingProposal, ...]
    unmatched: tuple[UnmatchedSourceAsset, ...]


@dataclass(frozen=True)
class AssetMappingListing:
    confirmed: tuple[AssetSourceMapping, ...]
    proposed: tuple[MappingProposal, ...]


class AssetMappingService:
    def __init__(self, session: Session) -> None:
        self._assets = AssetRepository(session)

    def list_for_source(
        self, source: ExternalSourceClient
    ) -> AssetMappingListing:
        confirmed = tuple(self._assets.list_source_mappings())
        proposed = self.dry_run(source).proposed
        return AssetMappingListing(confirmed, proposed)

    def dry_run(self, source: ExternalSourceClient) -> MappingDryRun:
        selected = [
            asset
            for asset in source.fetch_assets()
            if asset.source_key == source.source_key
        ]
        selected.sort(
            key=lambda asset: (
                _KIND_RANK[asset.kind],
                asset.code,
                asset.source_asset_id,
            )
        )
        proposed: list[MappingProposal] = []
        unmatched: list[UnmatchedSourceAsset] = []
        for asset in selected:
            outcome = self._match(asset)
            if isinstance(outcome, MappingProposal):
                proposed.append(outcome)
            elif isinstance(outcome, UnmatchedSourceAsset):
                unmatched.append(outcome)
        return MappingDryRun(tuple(proposed), tuple(unmatched))

    def confirm(
        self,
        asset_type: str,
        asset_id: uuid.UUID,
        source_key: str,
        source_asset_id: str,
    ) -> AssetSourceMapping:
        if asset_type not in _ASSET_TYPES:
            raise ValidationError(
                "asset_type must be plant, inverter, or string"
            )
        if self._assets.get_asset(asset_type, asset_id) is None:
            raise NotFoundError(f"{asset_type} {asset_id} does not exist")
        if (
            self._assets.get_source_mapping(source_key, source_asset_id)
            is not None
        ):
            raise MappingConflictError("source asset id is already mapped")
        if (
            self._assets.get_source_mapping_for_asset(
                asset_type, asset_id, source_key
            )
            is not None
        ):
            raise MappingConflictError("asset already has this source key")
        return self._assets.add_source_mapping(
            AssetSourceMapping(
                asset_type=asset_type,
                asset_id=asset_id,
                source_key=source_key,
                source_asset_id=source_asset_id,
                confirmed_at=datetime.now(UTC),
            )
        )

    def _match(
        self, asset: SourceAsset
    ) -> MappingProposal | UnmatchedSourceAsset | None:
        if (
            self._assets.get_source_mapping(
                asset.source_key, asset.source_asset_id
            )
            is not None
        ):
            return None
        found = self._find(asset)
        if found is None:
            return _unmatched(asset)
        if (
            self._assets.get_source_mapping_for_asset(
                asset.kind, found.id, asset.source_key
            )
            is not None
        ):
            return _unmatched(asset)
        return MappingProposal(
            asset_type=asset.kind,
            asset_id=found.id,
            source_key=asset.source_key,
            source_asset_id=asset.source_asset_id,
            code=found.code,
        )

    def _find(self, asset: SourceAsset) -> _Row | None:
        if asset.kind == "plant":
            found = self._assets.get_plant_by_code(asset.code)
            if found is not None:
                return found
            return _only_named(self._assets.list_plants(), asset.name)
        if asset.kind == "inverter":
            plant = self._parent_plant(asset)
            if plant is None:
                return None
            found = self._assets.get_inverter_by_code(plant.id, asset.code)
            if found is not None:
                return found
            return _only_named(self._assets.list_inverters(plant.id), asset.name)
        inverter = self._parent_inverter(asset)
        if inverter is None:
            return None
        found = self._assets.get_string_by_code(inverter.id, asset.code)
        if found is not None:
            return found
        return _only_named(self._assets.list_strings(inverter.id), asset.name)

    def _parent_plant(self, asset: SourceAsset) -> Plant | None:
        parent_id = asset.parent_source_asset_id
        if parent_id is None:
            return None
        return self._assets.resolve_plant(asset.source_key, parent_id)

    def _parent_inverter(self, asset: SourceAsset) -> Inverter | None:
        parent_id = asset.parent_source_asset_id
        if parent_id is None:
            return None
        return self._assets.resolve_inverter(asset.source_key, parent_id)


def _only_named(rows: Sequence[_Row], name: str) -> _Row | None:
    named = [row for row in rows if row.name == name]
    if len(named) == 1:
        return named[0]
    return None


def _unmatched(asset: SourceAsset) -> UnmatchedSourceAsset:
    return UnmatchedSourceAsset(
        asset_type=asset.kind,
        source_key=asset.source_key,
        source_asset_id=asset.source_asset_id,
        code=asset.code,
    )
