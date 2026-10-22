import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.application.ingestion import IngestionCycle
from app.repositories.base import Repository, RepositoryError


class CycleWindow(NamedTuple):
    window_start: datetime
    window_end: datetime


def _source_filters(source_key: str, status: str | None) -> tuple[object, ...]:
    filters: list[object] = [IngestionCycle.source_key == source_key]
    if status is not None:
        filters.append(IngestionCycle.status == status)
    return tuple(filters)


class IngestionCycleRepository(Repository):
    def add(self, cycle: IngestionCycle) -> IngestionCycle:
        self._persist(cycle)
        return cycle

    def get(self, cycle_id: uuid.UUID) -> IngestionCycle | None:
        return self._session.get(IngestionCycle, cycle_id)

    def window_starts(
        self, cycle_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, CycleWindow]:
        if not cycle_ids:
            return {}
        rows = self._session.execute(
            select(
                IngestionCycle.id,
                IngestionCycle.window_start,
                IngestionCycle.window_end,
            ).where(IngestionCycle.id.in_(tuple(cycle_ids)))
        )
        return {
            cycle_id: CycleWindow(window_start, window_end)
            for cycle_id, window_start, window_end in rows
        }

    def has_succeeded_window(
        self,
        source_key: str,
        window_start: datetime,
        window_end: datetime,
    ) -> bool:
        found = self._session.scalar(
            select(IngestionCycle.id)
            .where(
                IngestionCycle.source_key == source_key,
                IngestionCycle.window_start == window_start,
                IngestionCycle.window_end == window_end,
                IngestionCycle.status == "succeeded",
            )
            .limit(1)
        )
        return found is not None

    def latest_for_source(self, source_key: str) -> IngestionCycle | None:
        return self._session.scalar(
            select(IngestionCycle)
            .where(IngestionCycle.source_key == source_key)
            .order_by(
                IngestionCycle.window_end.desc(),
                IngestionCycle.started_at.desc(),
            )
            .limit(1)
        )

    def list_by_source(
        self,
        source_key: str,
        *,
        limit: int,
        offset: int,
        status: str | None = None,
    ) -> list[IngestionCycle]:
        statement = (
            select(IngestionCycle)
            .where(*_source_filters(source_key, status))
            .order_by(IngestionCycle.window_start.desc(), IngestionCycle.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def count_by_source(self, source_key: str, *, status: str | None = None) -> int:
        count = self._session.scalar(
            select(func.count())
            .select_from(IngestionCycle)
            .where(*_source_filters(source_key, status))
        )
        return 0 if count is None else int(count)

    def close(
        self,
        cycle_id: uuid.UUID,
        *,
        status: str,
        finished_at: datetime,
        readings_received: int,
        readings_stored: int,
        readings_rejected: int,
        error_summary: str | None = None,
    ) -> IngestionCycle:
        cycle = self.get(cycle_id)
        if cycle is None:
            raise RepositoryError("ingestion cycle does not exist")
        cycle.status = status
        cycle.finished_at = finished_at
        cycle.readings_received = readings_received
        cycle.readings_stored = readings_stored
        cycle.readings_rejected = readings_rejected
        cycle.error_summary = error_summary
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise RepositoryError("record conflicts with an existing row") from exc
        return cycle
