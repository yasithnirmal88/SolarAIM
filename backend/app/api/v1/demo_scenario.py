"""Test-only demo scenario. Registered only when app_env is test."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_session,
    get_telemetry_session,
    require_permission,
)
from app.models.application.user import User
from app.schemas.operations import DemoScenarioResponse
from app.services.operations.demo_scenario import run_demo_scenario
from app.services.operations.e2e_reset import ResetRefused, reset_for_e2e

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


@router.post(
    "/e2e-reset",
    summary="Reset the end-to-end databases",
    description=(
        "Empty every table except roles and the master user, seed the catalog "
        "again and run the demo scenario. Only test databases are accepted."
    ),
)
def e2e_reset(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> DemoScenarioResponse:
    try:
        result = reset_for_e2e(application, telemetry, request.app.state.settings)
    except ResetRefused as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return DemoScenarioResponse(
        plant_id=result.plant_id,
        flag_string_id=result.flag_string_id,
        alert_id=result.alert_id,
        toggle_string_id=result.toggle_string_id,
    )
