import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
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
