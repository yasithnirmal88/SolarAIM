import uuid
from typing import Any

from sqlalchemy import select

from app.models.application.assets import (
    AssetSourceMapping,
    Inverter,
    Panel,
    Plant,
    SolarString,
)
from app.repositories.base import Repository, RepositoryError


class AssetRepository(Repository):
    def add_plant(self, plant: Plant) -> Plant:
        self._reject_if_taken(
            select(Plant.id).where(Plant.code == plant.code),
            "duplicate plant code",
        )
        self._reject_duplicate_source(
            Plant, plant.source_key, plant.source_asset_id
        )
        self._persist(plant)
        return plant

    def get_plant(self, plant_id: uuid.UUID) -> Plant | None:
        return self._session.get(Plant, plant_id)

    def get_plant_by_code(self, code: str) -> Plant | None:
        return self._session.scalar(select(Plant).where(Plant.code == code))

    def get_plant_by_source(
        self, source_key: str, source_asset_id: str
    ) -> Plant | None:
        return self._by_source(Plant, source_key, source_asset_id)

    def list_plants(self) -> list[Plant]:
        return list(self._session.scalars(select(Plant).order_by(Plant.code)).all())

    def set_plant_active(self, plant_id: uuid.UUID, active: bool) -> Plant:
        plant = self._require(Plant, plant_id, "plant")
        plant.active = active
        self._session.flush()
        return plant

    def add_inverter(self, inverter: Inverter) -> Inverter:
        if self._session.get(Plant, inverter.plant_id) is None:
            raise RepositoryError("parent plant does not exist")
        self._reject_if_taken(
            select(Inverter.id).where(
                Inverter.plant_id == inverter.plant_id,
                Inverter.code == inverter.code,
            ),
            "duplicate inverter code",
        )
        self._reject_duplicate_source(
            Inverter, inverter.source_key, inverter.source_asset_id
        )
        self._persist(inverter)
        return inverter

    def get_inverter(self, inverter_id: uuid.UUID) -> Inverter | None:
        return self._session.get(Inverter, inverter_id)

    def get_inverter_by_code(
        self, plant_id: uuid.UUID, code: str
    ) -> Inverter | None:
        return self._session.scalar(
            select(Inverter).where(
                Inverter.plant_id == plant_id,
                Inverter.code == code,
            )
        )

    def get_inverter_by_source(
        self, source_key: str, source_asset_id: str
    ) -> Inverter | None:
        return self._by_source(Inverter, source_key, source_asset_id)

    def list_inverters(self, plant_id: uuid.UUID) -> list[Inverter]:
        statement = (
            select(Inverter)
            .where(Inverter.plant_id == plant_id)
            .order_by(Inverter.code)
        )
        return list(self._session.scalars(statement).all())

    def set_inverter_active(self, inverter_id: uuid.UUID, active: bool) -> Inverter:
        inverter = self._require(Inverter, inverter_id, "inverter")
        inverter.active = active
        self._session.flush()
        return inverter

    def add_string(self, solar_string: SolarString) -> SolarString:
        if self._session.get(Inverter, solar_string.inverter_id) is None:
            raise RepositoryError("parent inverter does not exist")
        self._reject_if_taken(
            select(SolarString.id).where(
                SolarString.inverter_id == solar_string.inverter_id,
                SolarString.code == solar_string.code,
            ),
            "duplicate string code",
        )
        self._reject_duplicate_source(
            SolarString, solar_string.source_key, solar_string.source_asset_id
        )
        self._persist(solar_string)
        return solar_string

    def get_string(self, string_id: uuid.UUID) -> SolarString | None:
        return self._session.get(SolarString, string_id)

    def get_string_by_code(
        self, inverter_id: uuid.UUID, code: str
    ) -> SolarString | None:
        return self._session.scalar(
            select(SolarString).where(
                SolarString.inverter_id == inverter_id,
                SolarString.code == code,
            )
        )

    def get_string_by_source(
        self, source_key: str, source_asset_id: str
    ) -> SolarString | None:
        return self._by_source(SolarString, source_key, source_asset_id)

    def list_strings(self, inverter_id: uuid.UUID) -> list[SolarString]:
        statement = (
            select(SolarString)
            .where(SolarString.inverter_id == inverter_id)
            .order_by(SolarString.code)
        )
        return list(self._session.scalars(statement).all())

    def list_strings_for_plant(self, plant_id: uuid.UUID) -> list[SolarString]:
        statement = (
            select(SolarString)
            .join(Inverter, SolarString.inverter_id == Inverter.id)
            .where(Inverter.plant_id == plant_id)
            .order_by(Inverter.code, SolarString.code)
        )
        return list(self._session.scalars(statement).all())

    def set_string_active(self, string_id: uuid.UUID, active: bool) -> SolarString:
        solar_string = self._require(SolarString, string_id, "string")
        solar_string.active = active
        self._session.flush()
        return solar_string

    def set_string_monitored(
        self, string_id: uuid.UUID, monitored: bool
    ) -> SolarString:
        solar_string = self._require(SolarString, string_id, "string")
        solar_string.monitored = monitored
        self._session.flush()
        return solar_string

    def add_panel(self, panel: Panel) -> Panel:
        if self._session.get(SolarString, panel.string_id) is None:
            raise RepositoryError("parent string does not exist")
        self._reject_if_taken(
            select(Panel.id).where(
                Panel.string_id == panel.string_id,
                Panel.code == panel.code,
            ),
            "duplicate panel code",
        )
        self._reject_if_taken(
            select(Panel.id).where(
                Panel.string_id == panel.string_id,
                Panel.position == panel.position,
            ),
            "duplicate panel position",
        )
        self._persist(panel)
        return panel

    def get_panel(self, panel_id: uuid.UUID) -> Panel | None:
        return self._session.get(Panel, panel_id)

    def get_panel_by_code(self, string_id: uuid.UUID, code: str) -> Panel | None:
        return self._session.scalar(
            select(Panel).where(Panel.string_id == string_id, Panel.code == code)
        )

    def list_panels(self, string_id: uuid.UUID) -> list[Panel]:
        statement = (
            select(Panel).where(Panel.string_id == string_id).order_by(Panel.position)
        )
        return list(self._session.scalars(statement).all())

    def list_panel_ids_for_plant(self, plant_id: uuid.UUID) -> list[uuid.UUID]:
        statement = (
            select(Panel.id)
            .join(SolarString, Panel.string_id == SolarString.id)
            .join(Inverter, SolarString.inverter_id == Inverter.id)
            .where(Inverter.plant_id == plant_id)
        )
        return list(self._session.scalars(statement).all())

    def set_panel_active(self, panel_id: uuid.UUID, active: bool) -> Panel:
        panel = self._require(Panel, panel_id, "panel")
        panel.active = active
        self._session.flush()
        return panel

    def add_source_mapping(
        self, mapping: AssetSourceMapping
    ) -> AssetSourceMapping:
        self._persist(mapping)
        return mapping

    def get_source_mapping(
        self, source_key: str, source_asset_id: str
    ) -> AssetSourceMapping | None:
        return self._session.scalar(
            select(AssetSourceMapping).where(
                AssetSourceMapping.source_key == source_key,
                AssetSourceMapping.source_asset_id == source_asset_id,
            )
        )

    def get_source_mapping_for_asset(
        self, asset_type: str, asset_id: uuid.UUID, source_key: str
    ) -> AssetSourceMapping | None:
        return self._session.scalar(
            select(AssetSourceMapping).where(
                AssetSourceMapping.asset_type == asset_type,
                AssetSourceMapping.asset_id == asset_id,
                AssetSourceMapping.source_key == source_key,
            )
        )

    def list_source_mappings(self) -> list[AssetSourceMapping]:
        statement = select(AssetSourceMapping).order_by(
            AssetSourceMapping.asset_type,
            AssetSourceMapping.source_key,
            AssetSourceMapping.source_asset_id,
            AssetSourceMapping.id,
        )
        return list(self._session.scalars(statement).all())

    def get_asset(
        self, asset_type: str, asset_id: uuid.UUID
    ) -> Plant | Inverter | SolarString | None:
        if asset_type == "plant":
            return self.get_plant(asset_id)
        if asset_type == "inverter":
            return self.get_inverter(asset_id)
        if asset_type == "string":
            return self.get_string(asset_id)
        return None

    def resolve_plant(
        self, source_key: str, source_asset_id: str
    ) -> Plant | None:
        """Mapping row first, then the plant source columns."""
        mapped = self._asset_from_mapping("plant", source_key, source_asset_id)
        if isinstance(mapped, Plant):
            return mapped
        return self.get_plant_by_source(source_key, source_asset_id)

    def resolve_inverter(
        self, source_key: str, source_asset_id: str
    ) -> Inverter | None:
        """Mapping row first, then the inverter source columns."""
        mapped = self._asset_from_mapping(
            "inverter", source_key, source_asset_id
        )
        if isinstance(mapped, Inverter):
            return mapped
        return self.get_inverter_by_source(source_key, source_asset_id)

    def resolve_string(
        self, source_key: str, source_asset_id: str
    ) -> SolarString | None:
        """Mapping row first, then the string source columns."""
        mapped = self._asset_from_mapping("string", source_key, source_asset_id)
        if isinstance(mapped, SolarString):
            return mapped
        return self.get_string_by_source(source_key, source_asset_id)

    def _asset_from_mapping(
        self, asset_type: str, source_key: str, source_asset_id: str
    ) -> Plant | Inverter | SolarString | None:
        mapping = self.get_source_mapping(source_key, source_asset_id)
        if mapping is None or mapping.asset_type != asset_type:
            return None
        return self.get_asset(asset_type, mapping.asset_id)

    def _reject_if_taken(self, statement: Any, message: str) -> None:
        if self._session.scalar(statement.limit(1)) is not None:
            raise RepositoryError(message)

    def _reject_duplicate_source(
        self,
        model: type[Plant] | type[Inverter] | type[SolarString],
        source_key: str | None,
        source_asset_id: str | None,
    ) -> None:
        if source_key is None or source_asset_id is None:
            return
        self._reject_if_taken(
            select(model.id).where(
                model.source_key == source_key,
                model.source_asset_id == source_asset_id,
            ),
            "duplicate source mapping",
        )

    def _by_source(
        self,
        model: type[Plant] | type[Inverter] | type[SolarString],
        source_key: str,
        source_asset_id: str,
    ) -> Any:
        return self._session.scalar(
            select(model).where(
                model.source_key == source_key,
                model.source_asset_id == source_asset_id,
            )
        )

    def _require(self, model: type[Any], entity_id: uuid.UUID, label: str) -> Any:
        row = self._session.get(model, entity_id)
        if row is None:
            raise RepositoryError(f"{label} does not exist")
        return row
