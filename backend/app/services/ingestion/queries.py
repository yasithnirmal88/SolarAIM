"""List and fetch ingestion cycles for a plant's source."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models.application.ingestion import IngestionCycle
from app.repositories.assets import AssetRepository
from app.repositories.ingestion_cycles import IngestionCycleRepository


@dataclass(frozen=True)
class CyclePage:
    items: list[IngestionCycle]
    total: int
    limit: int
    offset: int


class CycleQuery:
    def __init__(self, session: Session) -> None:
        self._assets = AssetRepository(session)
        self._cycles = IngestionCycleRepository(session)

    def list_for_plant(
        self,
        plant_id: uuid.UUID,
        *,
        limit: int,
        offset: int,
        status: str | None = None,
    ) -> CyclePage:
        plant = self._assets.get_plant(plant_id)
        if plant is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        chosen = _status(status)
        source_key = plant.source_key
        if source_key is None:
            return CyclePage(items=[], total=0, limit=limit, offset=offset)
        return CyclePage(
            items=self._cycles.list_by_source(
                source_key, limit=limit, offset=offset, status=chosen
            ),
            total=self._cycles.count_by_source(source_key, status=chosen),
            limit=limit,
            offset=offset,
        )

    def get(self, cycle_id: uuid.UUID) -> IngestionCycle:
        cycle = self._cycles.get(cycle_id)
        if cycle is None:
            raise NotFoundError(f"cycle {cycle_id} does not exist")
        return cycle


def _status(status: str | None) -> str | None:
    if status is None:
        return None
    chosen = status.strip()
    if chosen == "":
        return None
    return chosen
