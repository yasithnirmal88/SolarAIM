import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, get_telemetry_session, require_permission
from app.models.application.user import User
from app.schemas.performance import (
    DayPerformanceResponse,
    PerformanceResponse,
    StringLossResponse,
)
from app.services.reports.export import to_csv, to_pdf
from app.services.reports.performance import PerformanceReport, PerformanceService

router = APIRouter(tags=["performance"])

_RANGE = (
    "Plant-local calendar days in the half-open range [from, to), at most 31 days."
)


def _report(
    request: Request,
    application: Session,
    telemetry: Session,
    plant_id: uuid.UUID,
    first_day: date,
    end_day: date,
) -> PerformanceReport:
    service = PerformanceService(application, telemetry, request.app.state.settings)
    return service.daily(plant_id, first_day, end_day)


def _response(report: PerformanceReport) -> PerformanceResponse:
    return PerformanceResponse(
        plant_id=report.plant_id,
        plant_name=report.plant_name,
        timezone=report.timezone,
        first_day=report.first_day,
        end_day=report.end_day,
        tariff_lkr_per_kwh=report.tariff_lkr_per_kwh,
        dc_capacity_kwp=report.dc_capacity_kwp,
        low_current_ratio=report.low_current_ratio,
        days=[
            DayPerformanceResponse(
                date=day.day,
                yield_kwh=day.yield_kwh,
                insolation_kwh_m2=day.insolation_kwh_m2,
                pr=day.pr,
                pr_note=day.pr_note,
                expected_kwh=day.expected_kwh,
                lost_kwh=day.lost_kwh,
                lost_lkr=day.lost_lkr,
                loss_note=day.loss_note,
                judged_readings=day.judged_readings,
                string_readings=day.string_readings,
                strings=[
                    StringLossResponse(
                        string_id=loss.string_id,
                        string_code=loss.string_code,
                        inverter_code=loss.inverter_code,
                        lost_kwh=loss.lost_kwh,
                        low_minutes=loss.low_minutes,
                        worst_ratio=loss.worst_ratio,
                        lost_lkr=loss.lost_lkr,
                    )
                    for loss in day.strings
                ],
            )
            for day in report.days
        ],
    )


def _filename(report: PerformanceReport, extension: str) -> str:
    return (
        f"solaraim-performance-{report.first_day.isoformat()}"
        f"-{report.end_day.isoformat()}.{extension}"
    )


@router.get(
    "/plants/{plant_id}/performance",
    summary="Daily performance ratio and string energy lost",
    description=(
        f"{_RANGE} PR = E / (P_dc × H) with E the day's yield (kWh), P_dc the "
        "configured DC capacity (kWp) and H the irradiation (kWh/m²) integrated "
        "from plant irradiance. Lost energy sums (expected − actual) current × "
        "voltage × interval over readings below the low-current ratio. LKR values "
        "are kWh × the configured tariff. Each figure is null with a note when an "
        "input is missing."
    ),
)
def get_performance(
    plant_id: uuid.UUID,
    request: Request,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> PerformanceResponse:
    return _response(_report(request, application, telemetry, plant_id, from_, to))


@router.get(
    "/plants/{plant_id}/performance/report.csv",
    summary="Performance report as CSV",
    description=f"{_RANGE} One plant row per day, then one row per string that lost energy.",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def get_performance_csv(
    plant_id: uuid.UUID,
    request: Request,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Response:
    report = _report(request, application, telemetry, plant_id, from_, to)
    return Response(
        content=to_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report, "csv")}"'},
    )


@router.get(
    "/plants/{plant_id}/performance/report.pdf",
    summary="Performance report as PDF",
    description=f"{_RANGE} A plain one- or two-page summary with the formulas used.",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_performance_pdf(
    plant_id: uuid.UUID,
    request: Request,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> Response:
    report = _report(request, application, telemetry, plant_id, from_, to)
    return Response(
        content=to_pdf(report),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report, "pdf")}"'},
    )
