import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, get_telemetry_session, require_permission
from app.models.application.user import User
from app.schemas.common import Page
from app.schemas.readings import (
    DailyYieldPoint,
    EnvironmentReadingPoint,
    LatestStringReading,
    PlantReadingHistoryPoint,
    PlantReadingResponse,
    StringReadingPoint,
    StringSnapshotResponse,
)
from app.schemas.time import TimeRangeQuery
from app.services.ingestion.readings import (
    EnvironmentPoint,
    LatestPoint,
    PlantHistoryPoint,
    PlantReadingPoint,
    ReadingService,
    StringHistoryPoint,
)

router = APIRouter(tags=["readings"])


def _time_range(
    from_: Annotated[AwareDatetime, Query(alias="from")],
    to: AwareDatetime,
) -> TimeRangeQuery:
    return TimeRangeQuery(from_=from_, to=to)


def _page[T](items: list[T]) -> Page[T]:
    count = len(items)
    return Page(items=items, total=count, limit=count, offset=0)


def _history_point(point: StringHistoryPoint) -> StringReadingPoint:
    return StringReadingPoint(
        observed_at=point.observed_at,
        current_a=point.current_a,
        voltage_v=point.voltage_v,
        quality=point.quality,
        expected_current_a=point.expected_current_a,
        deviation_ratio=point.deviation_ratio,
    )


def _environment_point(point: EnvironmentPoint) -> EnvironmentReadingPoint:
    return EnvironmentReadingPoint(
        observed_at=point.observed_at,
        irradiance_w_m2=point.irradiance_w_m2,
        ambient_temp_c=point.ambient_temp_c,
        module_temp_c=point.module_temp_c,
        wind_speed_ms=point.wind_speed_ms,
    )


def _plant_history_point(point: PlantHistoryPoint) -> PlantReadingHistoryPoint:
    return PlantReadingHistoryPoint(
        observed_at=point.observed_at,
        active_power_kw=point.active_power_kw,
        daily_yield_kwh=point.daily_yield_kwh,
        total_yield_kwh=point.total_yield_kwh,
    )


def _plant_point(point: PlantReadingPoint) -> PlantReadingResponse:
    return PlantReadingResponse(
        observed_at=point.observed_at,
        active_power_kw=point.active_power_kw,
        daily_yield_kwh=point.daily_yield_kwh,
        total_yield_kwh=point.total_yield_kwh,
    )


def _latest_point(point: LatestPoint) -> LatestStringReading:
    return LatestStringReading(
        string_id=point.string_id,
        observed_at=point.observed_at,
        current_a=point.current_a,
        voltage_v=point.voltage_v,
        quality=point.quality,
        expected_current_a=point.expected_current_a,
        deviation_ratio=point.deviation_ratio,
    )


def _readings(
    request: Request, application: Session, telemetry: Session
) -> ReadingService:
    return ReadingService(application, telemetry, request.app.state.settings)


@router.get(
    "/strings/{string_id}/readings",
    summary="List string readings",
    description="Return string readings in a half-open time range.",
)
def list_string_readings(
    string_id: uuid.UUID,
    bounds: Annotated[TimeRangeQuery, Depends(_time_range)],
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Page[StringReadingPoint]:
    points = _readings(request, application, telemetry).string_history(
        string_id, bounds.from_, bounds.to
    )
    return _page([_history_point(point) for point in points])


@router.get(
    "/plants/{plant_id}/environment",
    summary="List environment readings",
    description="Return environment readings in a half-open time range.",
)
def list_environment(
    plant_id: uuid.UUID,
    bounds: Annotated[TimeRangeQuery, Depends(_time_range)],
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Page[EnvironmentReadingPoint]:
    points = _readings(request, application, telemetry).environment_history(
        plant_id, bounds.from_, bounds.to
    )
    return _page([_environment_point(point) for point in points])


@router.get(
    "/plants/{plant_id}/latest",
    summary="Latest reading per string",
    description="Return the latest reading for each string of one plant.",
)
def latest_readings(
    plant_id: uuid.UUID,
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Page[LatestStringReading]:
    points = _readings(request, application, telemetry).latest(plant_id)
    return _page([_latest_point(point) for point in points])


@router.get(
    "/plants/{plant_id}/string-snapshot",
    summary="String values for the heatmap",
    description=(
        "Return the latest reading per string when at least one can be judged "
        "against a baseline (state live). At night, below the baseline "
        "irradiance floor (EVAL_MIN_IRRADIANCE_W_M2), or when no baseline cell covers the hour, return "
        "the most recent daylight cycle within seven days that had baseline "
        "coverage (state last_daylight, as_of is its time), or no items "
        "(state none)."
    ),
)
def string_snapshot(
    plant_id: uuid.UUID,
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> StringSnapshotResponse:
    snapshot = _readings(request, application, telemetry).snapshot(plant_id)
    return StringSnapshotResponse(
        state=snapshot.state,
        reason=snapshot.reason,
        as_of=snapshot.as_of,
        latest_observed_at=snapshot.latest_observed_at,
        latest_irradiance_w_m2=snapshot.latest_irradiance_w_m2,
        items=[_latest_point(point) for point in snapshot.items],
    )


@router.get(
    "/plants/{plant_id}/plant-reading",
    summary="Latest plant power",
    description=(
        "Return the latest plant power reading. "
        "Every field is null when the plant has no stored row."
    ),
)
def get_plant_reading(
    plant_id: uuid.UUID,
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> PlantReadingResponse:
    point = _readings(request, application, telemetry).plant_reading(plant_id)
    return _plant_point(point)


@router.get(
    "/plants/{plant_id}/plant-readings",
    summary="List plant power readings",
    description=(
        "Return plant power readings in a half-open time range. "
        "daily_yield_kwh is the cumulative yield for the plant's local day "
        "at that instant, not the energy produced in the interval. "
        "Hourly yield is the difference between daily_yield_kwh values."
    ),
)
def list_plant_readings(
    plant_id: uuid.UUID,
    bounds: Annotated[TimeRangeQuery, Depends(_time_range)],
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Page[PlantReadingHistoryPoint]:
    points = _readings(request, application, telemetry).plant_history(
        plant_id, bounds.from_, bounds.to
    )
    return _page([_plant_history_point(point) for point in points])


@router.get(
    "/plants/{plant_id}/daily-yield",
    summary="List daily plant yield",
    description=(
        "Return one row per plant-local calendar day in the half-open date range "
        "[from, to), at most 366 days. yield_kwh is the largest daily_yield_kwh "
        "stored for that day, which is the day's yield so far. "
        "Days with no plant reading are omitted."
    ),
)
def list_daily_yield(
    plant_id: uuid.UUID,
    request: Request,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Page[DailyYieldPoint]:
    values = _readings(request, application, telemetry).daily_yield(
        plant_id, from_, to
    )
    return _page(
        [DailyYieldPoint(date=value.day, yield_kwh=value.yield_kwh) for value in values]
    )
