import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.ingestion import IngestionCycle
from app.repositories.base import Repository, RepositoryError


class AnomalyRepository(Repository):
    def add_evaluation(self, evaluation: AnomalyEvaluation) -> AnomalyEvaluation:
        self._persist(evaluation)
        return evaluation

    def list_evaluations(
        self, string_id: uuid.UUID, cycle_id: uuid.UUID
    ) -> list[AnomalyEvaluation]:
        statement = (
            select(AnomalyEvaluation)
            .where(
                AnomalyEvaluation.string_id == string_id,
                AnomalyEvaluation.cycle_id == cycle_id,
            )
            .order_by(AnomalyEvaluation.evaluated_at, AnomalyEvaluation.id)
        )
        return list(self._session.scalars(statement).all())

    def get_state(
        self, string_id: uuid.UUID, fingerprint: str
    ) -> AnomalyConfirmationState | None:
        return self._session.scalar(
            select(AnomalyConfirmationState).where(
                AnomalyConfirmationState.string_id == string_id,
                AnomalyConfirmationState.fingerprint == fingerprint,
            )
        )

    def get_evaluation(
        self, string_id: uuid.UUID, cycle_id: uuid.UUID
    ) -> AnomalyEvaluation | None:
        return self._session.scalar(
            select(AnomalyEvaluation).where(
                AnomalyEvaluation.string_id == string_id,
                AnomalyEvaluation.cycle_id == cycle_id,
            )
        )

    def list_for_cycle(self, cycle_id: uuid.UUID) -> list[AnomalyEvaluation]:
        statement = (
            select(AnomalyEvaluation)
            .where(AnomalyEvaluation.cycle_id == cycle_id)
            .order_by(
                AnomalyEvaluation.observed_at.asc().nulls_last(),
                AnomalyEvaluation.id,
            )
        )
        return list(self._session.scalars(statement).all())

    def list_for_string_between(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[AnomalyEvaluation]:
        """Evaluations whose ``observed_at`` falls in half-open ``[start, end)``."""
        statement = (
            select(AnomalyEvaluation)
            .where(
                AnomalyEvaluation.string_id == string_id,
                AnomalyEvaluation.observed_at >= start,
                AnomalyEvaluation.observed_at < end,
            )
            .order_by(AnomalyEvaluation.observed_at, AnomalyEvaluation.id)
        )
        return list(self._session.scalars(statement).all())

    def list_observed_inclusive(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[AnomalyEvaluation]:
        """Evaluations whose ``observed_at`` falls in inclusive ``[start, end]``."""
        statement = (
            select(AnomalyEvaluation)
            .where(
                AnomalyEvaluation.string_id == string_id,
                AnomalyEvaluation.observed_at >= start,
                AnomalyEvaluation.observed_at <= end,
            )
            .order_by(AnomalyEvaluation.observed_at, AnomalyEvaluation.id)
        )
        return list(self._session.scalars(statement).all())

    def count_outcomes(self, cycle_id: uuid.UUID) -> dict[str, int]:
        counts = {"normal": 0, "abnormal": 0, "ineligible": 0}
        rows = self._session.execute(
            select(AnomalyEvaluation.outcome, func.count())
            .where(AnomalyEvaluation.cycle_id == cycle_id)
            .group_by(AnomalyEvaluation.outcome)
        )
        for outcome, count in rows:
            if outcome in counts:
                counts[outcome] = int(count)
        return counts

    def list_potential(
        self,
        string_ids: Sequence[uuid.UUID],
        *,
        limit: int,
        offset: int,
    ) -> list[AnomalyConfirmationState]:
        if not string_ids:
            return []
        statement = (
            select(AnomalyConfirmationState)
            .where(
                AnomalyConfirmationState.string_id.in_(tuple(string_ids)),
                AnomalyConfirmationState.state == "potential",
            )
            .order_by(
                AnomalyConfirmationState.updated_at.desc(),
                AnomalyConfirmationState.string_id,
                AnomalyConfirmationState.fingerprint,
            )
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def count_potential(self, string_ids: Sequence[uuid.UUID]) -> int:
        if not string_ids:
            return 0
        count = self._session.scalar(
            select(func.count())
            .select_from(AnomalyConfirmationState)
            .where(
                AnomalyConfirmationState.string_id.in_(tuple(string_ids)),
                AnomalyConfirmationState.state == "potential",
            )
        )
        return 0 if count is None else int(count)

    def has_evaluations(self, cycle_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            select(AnomalyEvaluation.id)
            .where(AnomalyEvaluation.cycle_id == cycle_id)
            .limit(1)
        )
        return found is not None

    def latest_evaluated_window_end(self, source_key: str) -> datetime | None:
        """Latest window_end of a cycle for this source that has an evaluation."""
        evaluated = (
            select(AnomalyEvaluation.id)
            .where(AnomalyEvaluation.cycle_id == IngestionCycle.id)
            .exists()
        )
        return self._session.scalar(
            select(func.max(IngestionCycle.window_end)).where(
                IngestionCycle.source_key == source_key,
                evaluated,
            )
        )

    def other_open_states_for_update(
        self, string_id: uuid.UUID, exclude_fingerprint: str | None
    ) -> list[AnomalyConfirmationState]:
        """Non-``none`` rows of the string, locked in fingerprint order."""
        statement = select(AnomalyConfirmationState).where(
            AnomalyConfirmationState.string_id == string_id,
            AnomalyConfirmationState.state != "none",
        )
        if exclude_fingerprint is not None:
            statement = statement.where(
                AnomalyConfirmationState.fingerprint != exclude_fingerprint
            )
        statement = (
            statement.order_by(AnomalyConfirmationState.fingerprint)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self._session.scalars(statement).all())

    def get_or_create_state_for_update(
        self, string_id: uuid.UUID, fingerprint: str
    ) -> AnomalyConfirmationState:
        try:
            with self._session.begin_nested():
                self._session.execute(
                    insert(AnomalyConfirmationState)
                    .values(
                        id=uuid.uuid4(),
                        string_id=string_id,
                        fingerprint=fingerprint,
                    )
                    .on_conflict_do_nothing(
                        index_elements=["string_id", "fingerprint"]
                    )
                )
        except IntegrityError as exc:
            raise RepositoryError("string does not exist") from exc
        statement = (
            select(AnomalyConfirmationState)
            .where(
                AnomalyConfirmationState.string_id == string_id,
                AnomalyConfirmationState.fingerprint == fingerprint,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).one()
