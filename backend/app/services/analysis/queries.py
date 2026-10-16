"""Read evaluations, outcome counts, and potential confirmation states."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.repositories.anomaly import AnomalyRepository
from app.repositories.assets import AssetRepository
from app.repositories.ingestion_cycles import IngestionCycleRepository

_MAX_RANGE = timedelta(days=7)


@dataclass(frozen=True)
class OutcomeCounts:
    normal: int
    abnormal: int
    ineligible: int


@dataclass(frozen=True)
class FlagPage:
    items: list[AnomalyConfirmationState]
    total: int
    limit: int
    offset: int


class AnalysisQuery:
    def __init__(self, session: Session) -> None:
        self._assets = AssetRepository(session)
        self._cycles = IngestionCycleRepository(session)
        self._anomaly = AnomalyRepository(session)

    def outcome_counts(self, cycle_id: uuid.UUID) -> OutcomeCounts:
        counts = self._anomaly.count_outcomes(cycle_id)
        return OutcomeCounts(
            normal=counts["normal"],
            abnormal=counts["abnormal"],
            ineligible=counts["ineligible"],
        )

    def evaluations_for_cycle(
        self, cycle_id: uuid.UUID
    ) -> list[AnomalyEvaluation]:
        if self._cycles.get(cycle_id) is None:
            raise NotFoundError(f"cycle {cycle_id} does not exist")
        return self._anomaly.list_for_cycle(cycle_id)

    def evaluations_for_string(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[AnomalyEvaluation]:
        if self._assets.get_string(string_id) is None:
            raise NotFoundError(f"string {string_id} does not exist")
        if end - start > _MAX_RANGE:
            raise ValidationError("range longer than 7 days")
        return self._anomaly.list_for_string_between(string_id, start, end)

    def evaluations_inclusive(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[AnomalyEvaluation]:
        """Evaluations whose ``observed_at`` falls in inclusive ``[start, end]``."""
        return self._anomaly.list_observed_inclusive(string_id, start, end)

    def flags(
        self, plant_id: uuid.UUID, *, limit: int, offset: int
    ) -> FlagPage:
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        string_ids = [
            row.id for row in self._assets.list_strings_for_plant(plant_id)
        ]
        return FlagPage(
            items=self._anomaly.list_potential(
                string_ids, limit=limit, offset=offset
            ),
            total=self._anomaly.count_potential(string_ids),
            limit=limit,
            offset=offset,
        )
