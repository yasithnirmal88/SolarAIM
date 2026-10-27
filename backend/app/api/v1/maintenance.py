import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.core.errors import ValidationError
from app.models.application.maintenance import MaintenanceTask
from app.models.application.user import User
from app.schemas.common import Page
from app.schemas.maintenance import (
    MaintenanceCompleteRequest,
    MaintenanceCreateRequest,
    MaintenanceTaskResponse,
)
from app.services.maintenance.service import MaintenanceService

router = APIRouter(tags=["maintenance"])


def _task(task: MaintenanceTask) -> MaintenanceTaskResponse:
    return MaintenanceTaskResponse(
        id=task.id,
        asset_type=task.asset_type,
        asset_id=task.asset_id,
        alert_id=task.alert_id,
        title=task.title,
        description=task.description,
        assignee=task.assignee,
        status=task.status,
        created_at=task.created_at,
        updated_at=task.updated_at,
        completion_note=task.completion_note,
        due_date=task.due_date,
    )


@router.get(
    "/plants/{plant_id}/maintenance",
    summary="List maintenance tasks",
    description="Return maintenance tasks whose asset belongs to one plant.",
)
def list_maintenance(
    plant_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[str | None, Query()] = None,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[MaintenanceTaskResponse]:
    page = MaintenanceService(session).list_for_plant(
        plant_id, status=status, limit=limit, offset=offset
    )
    return Page(
        items=[_task(task) for task in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/maintenance",
    summary="Create a maintenance task",
    description="Create a task from an alert or from an asset.",
)
def create_maintenance(
    body: MaintenanceCreateRequest,
    user: User = Depends(require_permission("manage_maintenance")),
    session: Session = Depends(get_app_session),
) -> MaintenanceTaskResponse:
    service = MaintenanceService(session)
    if body.alert_id is not None:
        task = service.create_from_alert(
            body.alert_id,
            user.id,
            body.title,
            description=body.description,
            assignee=body.assignee,
            due_date=body.due_date,
        )
    else:
        asset_type = body.asset_type
        asset_id = body.asset_id
        if asset_type is None or asset_id is None:
            raise ValidationError(
                "provide either alert_id or both asset_type and asset_id"
            )
        task = service.create_for_asset(
            asset_type,
            asset_id,
            user.id,
            body.title,
            description=body.description,
            assignee=body.assignee,
            due_date=body.due_date,
        )
    return _task(task)


@router.get(
    "/maintenance/{task_id}",
    summary="Get a maintenance task",
    description="Return one maintenance task.",
)
def get_maintenance(
    task_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> MaintenanceTaskResponse:
    return _task(MaintenanceService(session).get(task_id))


@router.post(
    "/maintenance/{task_id}/start",
    summary="Start a maintenance task",
    description="Move an open task to in progress.",
)
def start_maintenance(
    task_id: uuid.UUID,
    user: User = Depends(require_permission("manage_maintenance")),
    session: Session = Depends(get_app_session),
) -> MaintenanceTaskResponse:
    return _task(MaintenanceService(session).start(task_id, user.id))


@router.post(
    "/maintenance/{task_id}/complete",
    summary="Complete a maintenance task",
    description="Complete an open or in-progress task. A note is required.",
)
def complete_maintenance(
    task_id: uuid.UUID,
    body: MaintenanceCompleteRequest,
    user: User = Depends(require_permission("manage_maintenance")),
    session: Session = Depends(get_app_session),
) -> MaintenanceTaskResponse:
    return _task(MaintenanceService(session).complete(task_id, user.id, body.note))
