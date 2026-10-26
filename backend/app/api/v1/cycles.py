import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.ingestion import IngestionCycle
from app.models.application.user import User
from app.repositories.ingestion_cycles import CycleWindow, IngestionCycleRepository
from app.schemas.common import Page
from app.schemas.cycles import (
    EvaluationCounts,
    IngestionCycleDetailResponse,
    IngestionCycleResponse,
)
from app.schemas.evaluations import EvaluationResponse
from app.schemas.flags import FlagResponse
from app.schemas.time import TimeRangeQuery
from app.services.analysis.queries import AnalysisQuery
from app.services.ingestion.queries import CycleQuery

router = APIRouter(tags=["cycles"])


def _time_range(
    from_: Annotated[AwareDatetime, Query(alias="from")],
    to: AwareDatetime,
) -> TimeRangeQuery:
    return TimeRangeQuery(from_=from_, to=to)


def _full_page[T](items: list[T]) -> Page[T]:
    count = len(items)
    return Page(items=items, total=count, limit=count, offset=0)


def _cycle(cycle: IngestionCycle) -> IngestionCycleResponse:
    return IngestionCycleResponse(
        id=cycle.id,
        source_key=cycle.source_key,
        window_start=cycle.window_start,
        window_end=cycle.window_end,
        started_at=cycle.started_at,
        finished_at=cycle.finished_at,
        status=cycle.status,
        readings_received=cycle.readings_received,
        readings_stored=cycle.readings_stored,
        readings_rejected=cycle.readings_rejected,
        error_summary=cycle.error_summary,
    )


def _evaluation(row: AnomalyEvaluation) -> EvaluationResponse:
    context: dict[str, Any] | None = row.context_json
    return EvaluationResponse(
        id=row.id,
        string_id=row.string_id,
        cycle_id=row.cycle_id,
        observed_at=row.observed_at,
        actual_current_a=row.actual_current_a,
        expected_current_a=row.expected_current_a,
        deviation_ratio=row.deviation_ratio,
        irradiance_w_m2=row.irradiance_w_m2,
        baseline_level=row.baseline_level,
        baseline_confidence=row.baseline_confidence,
        outcome=row.outcome,
        fingerprint=row.fingerprint,
        ineligibility_reason=row.ineligibility_reason,
        severity=row.severity,
        evaluated_at=row.evaluated_at,
        context_json=context,
    )


def _flag(
    row: AnomalyConfirmationState, windows: dict[uuid.UUID, CycleWindow]
) -> FlagResponse:
    window = (
        None
        if row.last_abnormal_cycle_id is None
        else windows.get(row.last_abnormal_cycle_id)
    )
    return FlagResponse(
        string_id=row.string_id,
        fingerprint=row.fingerprint,
        consecutive_count=row.consecutive_count,
        last_abnormal_cycle_id=row.last_abnormal_cycle_id,
        window_start=None if window is None else window.window_start,
        window_end=None if window is None else window.window_end,
    )


@router.get(
    "/plants/{plant_id}/cycles",
    summary="List ingestion cycles",
    description="Return ingestion cycles for one plant, newest first.",
)
def list_plant_cycles(
    plant_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[str | None, Query()] = None,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[IngestionCycleResponse]:
    page = CycleQuery(session).list_for_plant(
        plant_id, limit=limit, offset=offset, status=status
    )
    return Page(
        items=[_cycle(cycle) for cycle in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/cycles/{cycle_id}",
    summary="Get an ingestion cycle",
    description="Return one cycle with evaluation counts by outcome.",
)
def get_cycle(
    cycle_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> IngestionCycleDetailResponse:
    cycle = CycleQuery(session).get(cycle_id)
    counts = AnalysisQuery(session).outcome_counts(cycle_id)
    return IngestionCycleDetailResponse(
        **_cycle(cycle).model_dump(),
        evaluation_counts=EvaluationCounts(
            normal=counts.normal,
            abnormal=counts.abnormal,
            ineligible=counts.ineligible,
        ),
    )


@router.get(
    "/plants/{plant_id}/flags",
    summary="List potential flags",
    description=(
        "Return confirmation rows still in the potential state. "
        "window_start and window_end come from the last abnormal cycle."
    ),
)
def list_flags(
    plant_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[FlagResponse]:
    page = AnalysisQuery(session).flags(plant_id, limit=limit, offset=offset)
    windows = IngestionCycleRepository(session).window_starts(
        [
            row.last_abnormal_cycle_id
            for row in page.items
            if row.last_abnormal_cycle_id is not None
        ]
    )
    return Page(
        items=[_flag(row, windows) for row in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/strings/{string_id}/evaluations",
    summary="List evaluations for a string",
    description="Return evaluations for one string in a half-open time range.",
)
def list_string_evaluations(
    string_id: uuid.UUID,
    bounds: Annotated[TimeRangeQuery, Depends(_time_range)],
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[EvaluationResponse]:
    rows = AnalysisQuery(session).evaluations_for_string(
        string_id, bounds.from_, bounds.to
    )
    return _full_page([_evaluation(row) for row in rows])


@router.get(
    "/cycles/{cycle_id}/evaluations",
    summary="List evaluations for a cycle",
    description="Return evaluations recorded for one cycle.",
)
def list_cycle_evaluations(
    cycle_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[EvaluationResponse]:
    rows = AnalysisQuery(session).evaluations_for_cycle(cycle_id)
    return _full_page([_evaluation(row) for row in rows])
