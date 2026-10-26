import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.ingestion import IngestionCycle
from app.models.application.user import User
from app.schemas.assets import (
    InverterResponse,
    LastCycleSummary,
    PlantDetailResponse,
    PlantResponse,
    StringMonitoredPatch,
    StringResponse,
)
from app.services.assets.service import AssetService, PlantDetail

router = APIRouter(tags=["assets"])


def _plant(plant: Plant) -> PlantResponse:
    return PlantResponse(
        id=plant.id,
        code=plant.code,
        name=plant.name,
        timezone=plant.timezone,
        active=plant.active,
        source_key=plant.source_key,
    )


def _last_cycle(cycle: IngestionCycle | None) -> LastCycleSummary | None:
    if cycle is None:
        return None
    return LastCycleSummary(
        id=cycle.id,
        status=cycle.status,
        window_start=cycle.window_start,
        window_end=cycle.window_end,
    )


def _plant_detail(detail: PlantDetail) -> PlantDetailResponse:
    plant = detail.plant
    return PlantDetailResponse(
        id=plant.id,
        code=plant.code,
        name=plant.name,
        timezone=plant.timezone,
        active=plant.active,
        source_key=plant.source_key,
        string_count=detail.string_count,
        monitored_count=detail.monitored_count,
        open_alert_count=detail.open_alert_count,
        last_cycle=_last_cycle(detail.last_cycle),
    )


def _inverter(inverter: Inverter) -> InverterResponse:
    return InverterResponse(
        id=inverter.id,
        plant_id=inverter.plant_id,
        code=inverter.code,
        name=inverter.name,
        logger_code=inverter.logger_code,
        active=inverter.active,
    )


def _string(solar_string: SolarString) -> StringResponse:
    return StringResponse(
        id=solar_string.id,
        inverter_id=solar_string.inverter_id,
        code=solar_string.code,
        name=solar_string.name,
        input_index=solar_string.input_index,
        mppt_group=solar_string.mppt_group,
        monitored=solar_string.monitored,
        active=solar_string.active,
    )


@router.get(
    "/plants",
    summary="List plants",
    description="Return every plant.",
)
def list_plants(
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> list[PlantResponse]:
    return [_plant(plant) for plant in AssetService(session).list_plants()]


@router.get(
    "/plants/{plant_id}",
    summary="Get a plant",
    description="Return one plant with summary counts and the last cycle.",
)
def get_plant(
    plant_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> PlantDetailResponse:
    return _plant_detail(AssetService(session).get_plant(plant_id))


@router.get(
    "/plants/{plant_id}/inverters",
    summary="List inverters for a plant",
    description="Return the inverters of one plant.",
)
def list_inverters(
    plant_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> list[InverterResponse]:
    return [
        _inverter(inverter)
        for inverter in AssetService(session).list_inverters(plant_id)
    ]


@router.get(
    "/inverters/{inverter_id}",
    summary="Get an inverter",
    description="Return one inverter.",
)
def get_inverter(
    inverter_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> InverterResponse:
    return _inverter(AssetService(session).get_inverter(inverter_id))


@router.get(
    "/inverters/{inverter_id}/strings",
    summary="List strings for an inverter",
    description="Return the strings of one inverter.",
)
def list_strings(
    inverter_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> list[StringResponse]:
    return [
        _string(solar_string)
        for solar_string in AssetService(session).list_strings(inverter_id)
    ]


@router.get(
    "/strings/{string_id}",
    summary="Get a string",
    description="Return one string.",
)
def get_string(
    string_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> StringResponse:
    return _string(AssetService(session).get_string(string_id))


@router.patch(
    "/strings/{string_id}",
    summary="Set whether a string is monitored",
    description="Set monitored on one string.",
)
def set_string_monitored(
    string_id: uuid.UUID,
    body: StringMonitoredPatch,
    user: User = Depends(require_permission("toggle_monitored")),
    session: Session = Depends(get_app_session),
) -> StringResponse:
    solar_string = AssetService(session).set_string_monitored(
        string_id, body.monitored, user.id
    )
    return _string(solar_string)
