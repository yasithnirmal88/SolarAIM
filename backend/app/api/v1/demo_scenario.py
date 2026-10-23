"""Test-only demo scenario. Registered only when app_env is test."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_session,
    get_telemetry_session,
    require_permission,
)
from app.models.application.user import User
from app.schemas.operations import DemoScenarioResponse
from app.services.operations.demo_scenario import run_demo_scenario

router = APIRouter(prefix="/operations", tags=["operations"])


@router.post(
    "/demo-scenario",
    summary="Seed a demo flag and alert",
    description=(
        "Ingest two consecutive daylight windows and evaluate them. "
        "One string is flagged, one has an open alert, and one stays normal."
    ),
)
def demo_scenario(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> DemoScenarioResponse:
    result = run_demo_scenario(
        application, telemetry, request.app.state.settings
    )
    return DemoScenarioResponse(
        plant_id=result.plant_id,
        flag_string_id=result.flag_string_id,
        alert_id=result.alert_id,
        toggle_string_id=result.toggle_string_id,
    )
