import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.baseline import BaselineProfile
from app.models.application.user import User
from app.schemas.baselines import BaselineCellResponse
from app.services.baseline.queries import BaselineQuery

router = APIRouter(tags=["baselines"])


def _cell(row: BaselineProfile) -> BaselineCellResponse:
    return BaselineCellResponse(
        string_id=row.string_id,
        irradiance_bucket=row.irradiance_bucket,
        hour_of_day_local=row.hour_of_day_local,
        month=row.month,
        version=row.version,
        expected_current_a=row.expected_current_a,
        p10_current_a=row.p10_current_a,
        p90_current_a=row.p90_current_a,
        sample_count=row.sample_count,
    )


@router.get(
    "/strings/{string_id}/baselines",
    summary="List baseline cells",
    description="Return baseline cells for one string and version.",
)
def list_baseline_cells(
    string_id: uuid.UUID,
    version: Annotated[int | None, Query(ge=1)] = None,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> list[BaselineCellResponse]:
    rows = BaselineQuery(session).cells(string_id, version)
    return [_cell(row) for row in rows]
