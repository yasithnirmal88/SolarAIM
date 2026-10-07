"""Data endpoints. This module serves plant readings."""

from datetime import datetime
from typing import Annotated
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from mock_fusionsolar.loader.xlsx import Value
from mock_fusionsolar.model.catalog import Catalog
from mock_fusionsolar.model.series import TimeSeriesStore
from mock_fusionsolar.replay.clock import SimulatedClock
from mock_fusionsolar.replay.faults import FaultStore
from mock_fusionsolar.replay.readings import (
    ReadingsSlice,
    ServedReading,
    query_plant_readings,
)


def _require_offset(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("must include a timezone offset")
    return value


OffsetDateTime = Annotated[datetime, AfterValidator(_require_offset)]


class StringRow(BaseModel):
    id: str
    observed_at: datetime
    current_a: float | None
    voltage_v: float | None
    replayed: bool


class InverterRow(BaseModel):
    id: str
    observed_at: datetime
    active_power_kw: float | None
    status_text: str | None
    daily_energy_kwh: float | None
    internal_temp_c: float | None
    replayed: bool


class EnvironmentRow(BaseModel):
    id: str
    observed_at: datetime
    irradiance_w_m2: float | None
    ambient_temp_c: float | None
    module_temp_c: float | None
    wind_speed_ms: float | None
    wind_direction_deg: float | None
    daily_irradiation_kwh_m2: float | None
    status_text: str | None
    replayed: bool


class PlantRow(BaseModel):
    id: str
    observed_at: datetime
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None
    replayed: bool


class ReadingsBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    plant_id: str
    source_time: datetime
    window_from: datetime = Field(alias="from")
    to: datetime
    strings: list[StringRow]
    inverters: list[InverterRow]
    environment: list[EnvironmentRow]
    plant: list[PlantRow]
    next: str | None


def build_readings_router(
    catalog: Catalog,
    store: TimeSeriesStore,
    clock: SimulatedClock | None,
    faults: FaultStore,
) -> APIRouter:
    router = APIRouter()

    @router.get("/plants/{plant_id}/readings")
    def readings(
        plant_id: str,
        start: Annotated[OffsetDateTime, Query(alias="from")],
        end: Annotated[OffsetDateTime, Query(alias="to")],
    ) -> ReadingsBody:
        if start >= end:
            raise HTTPException(
                status_code=422, detail="from must be earlier than to"
            )
        plant = next(
            (item for item in catalog.plants if item.id == plant_id), None
        )
        if plant is None:
            raise HTTPException(status_code=404, detail="plant not found")
        assert clock is not None
        zone = ZoneInfo(plant.timezone)
        now = clock.now().astimezone(zone)
        window_from = start.astimezone(zone)
        window_to = end.astimezone(zone)
        if window_to > now:
            window_to = now
        page = query_plant_readings(
            catalog,
            store,
            faults,
            plant.id,
            window_from,
            window_to,
            plant_timezone=plant.timezone,
        )
        return _body(plant.id, now, window_from, window_to, page, zone)

    return router


def _body(
    plant_id: str,
    source_time: datetime,
    window_from: datetime,
    window_to: datetime,
    page: ReadingsSlice,
    zone: ZoneInfo,
) -> ReadingsBody:
    nxt = None
    if page.next_from is not None:
        nxt = _next_url(plant_id, page.next_from.astimezone(zone), window_to)
    return ReadingsBody(
        plant_id=plant_id,
        source_time=source_time,
        window_from=window_from,
        to=window_to,
        strings=[_string_row(row, zone) for row in page.strings],
        inverters=[_inverter_row(row, zone) for row in page.inverters],
        environment=[_environment_row(row, zone) for row in page.environment],
        plant=[_plant_row(row, zone) for row in page.plant],
        next=nxt,
    )


def _next_url(plant_id: str, start: datetime, end: datetime) -> str:
    query = urlencode({"from": start.isoformat(), "to": end.isoformat()})
    return f"/api/v1/plants/{plant_id}/readings?{query}"


def _string_row(row: ServedReading, zone: ZoneInfo) -> StringRow:
    return StringRow(
        id=row.device_id,
        observed_at=row.observed_at.astimezone(zone),
        current_a=_as_float(row.values.get("current_a")),
        voltage_v=_as_float(row.values.get("voltage_v")),
        replayed=row.replayed,
    )


def _inverter_row(row: ServedReading, zone: ZoneInfo) -> InverterRow:
    return InverterRow(
        id=row.device_id,
        observed_at=row.observed_at.astimezone(zone),
        active_power_kw=_as_float(row.values.get("active_power_kw")),
        status_text=_as_text(row.values.get("status_text")),
        daily_energy_kwh=_as_float(row.values.get("daily_energy_kwh")),
        internal_temp_c=_as_float(row.values.get("internal_temp_c")),
        replayed=row.replayed,
    )


def _environment_row(row: ServedReading, zone: ZoneInfo) -> EnvironmentRow:
    return EnvironmentRow(
        id=row.device_id,
        observed_at=row.observed_at.astimezone(zone),
        irradiance_w_m2=_as_float(row.values.get("irradiance_w_m2")),
        ambient_temp_c=_as_float(row.values.get("ambient_temp_c")),
        module_temp_c=_as_float(row.values.get("module_temp_c")),
        wind_speed_ms=_as_float(row.values.get("wind_speed_ms")),
        wind_direction_deg=_as_float(row.values.get("wind_direction_deg")),
        daily_irradiation_kwh_m2=_as_float(
            row.values.get("daily_irradiation_kwh_m2")
        ),
        status_text=_as_text(row.values.get("status_text")),
        replayed=row.replayed,
    )


def _plant_row(row: ServedReading, zone: ZoneInfo) -> PlantRow:
    return PlantRow(
        id=row.device_id,
        observed_at=row.observed_at.astimezone(zone),
        active_power_kw=_as_float(row.values.get("active_power_kw")),
        daily_yield_kwh=_as_float(row.values.get("daily_yield_kwh")),
        total_yield_kwh=_as_float(row.values.get("total_yield_kwh")),
        replayed=row.replayed,
    )


def _as_float(value: Value | None) -> float | None:
    if value is None:
        return None
    if type(value) is not float:
        raise TypeError(f"expected a number, got {value!r}")
    return value


def _as_text(value: Value | None) -> str | None:
    if value is None:
        return None
    if type(value) is not str:
        raise TypeError(f"expected text, got {value!r}")
    return value
