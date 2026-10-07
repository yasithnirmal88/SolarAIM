"""Clock, fault, cloud, and reload controls.

GET /api/v1/control/faults lists active faults and cloud events. It is a
control-only addition for the UI; the data contract does not include it.
Note that in the README.
"""

from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from mock_fusionsolar.replay.clock import SimulatedClock
from mock_fusionsolar.replay.faults import CloudEvent, Fault, FaultKind, FaultStore
from mock_fusionsolar.runtime import Runtime
from mock_fusionsolar.settings import ClockSpeed


def _require_offset(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("must include a timezone offset")
    return value


OffsetDateTime = Annotated[datetime, AfterValidator(_require_offset)]


class TimeBody(BaseModel):
    now: datetime
    speed: int
    paused: bool
    replay_start: datetime
    replay_end: datetime | None


class ClockCommand(BaseModel):
    speed: ClockSpeed | None = None
    jump_to: OffsetDateTime | None = None


class FaultCommand(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    string_id: str = Field(min_length=1)
    kind: FaultKind
    factor: float
    start: OffsetDateTime = Field(alias="from")
    end: OffsetDateTime = Field(alias="until")


class CloudCommand(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    string_ids: list[Annotated[str, Field(min_length=1)]] = Field(min_length=1)
    factor: float
    start: OffsetDateTime = Field(alias="from")
    end: OffsetDateTime = Field(alias="until")


class FaultView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    string_id: str
    kind: FaultKind
    factor: float
    start: datetime = Field(alias="from")
    end: datetime = Field(alias="until")


class CloudView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    string_ids: list[str]
    factor: float
    start: datetime = Field(alias="from")
    end: datetime = Field(alias="until")


class ActiveFaultsBody(BaseModel):
    faults: list[FaultView]
    clouds: list[CloudView]


class ReloadBody(BaseModel):
    loaded_files: int
    date_coverage: list[str]


def build_control_router(runtime: Runtime) -> APIRouter:
    router = APIRouter()
    zone = ZoneInfo(runtime.settings.plant_timezone)

    @router.get("/time")
    def time_now() -> TimeBody:
        return _time_body(runtime, zone)

    @router.post("/control/clock")
    def set_clock(command: ClockCommand) -> TimeBody:
        clock = _require_clock(runtime)
        if command.speed is not None:
            clock.set_speed(command.speed)
        if command.jump_to is not None:
            clock.jump_to(command.jump_to)
        return _time_body(runtime, zone)

    @router.get("/control/faults")
    def list_faults() -> ActiveFaultsBody:
        return _active(runtime.faults, zone)

    @router.post("/control/faults", status_code=201)
    def create_fault(command: FaultCommand) -> FaultView:
        _require_window(command.start, command.end)
        fault = runtime.faults.add_fault(
            command.string_id,
            command.kind,
            factor=command.factor,
            start=command.start,
            end=command.end,
        )
        return _fault_view(fault, zone)

    @router.delete("/control/faults/{fault_id}", status_code=204)
    def delete_fault(fault_id: str) -> None:
        try:
            runtime.faults.remove_fault(fault_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="fault not found") from None

    @router.post("/control/cloud", status_code=201)
    def create_cloud(command: CloudCommand) -> CloudView:
        _require_window(command.start, command.end)
        event = runtime.faults.add_cloud(
            command.string_ids,
            factor=command.factor,
            start=command.start,
            end=command.end,
        )
        return _cloud_view(event, zone)

    @router.post("/control/reload")
    def reload_reports() -> ReloadBody:
        runtime.reload_reports()
        return ReloadBody(
            loaded_files=runtime.loaded_files,
            date_coverage=[day.isoformat() for day in runtime.covered_dates],
        )

    return router


def _require_clock(runtime: Runtime) -> SimulatedClock:
    if runtime.clock is None:
        raise HTTPException(status_code=503, detail="clock is not running")
    return runtime.clock


def _require_window(start: datetime, end: datetime) -> None:
    if start >= end:
        raise HTTPException(status_code=422, detail="from must be earlier than until")


def _time_body(runtime: Runtime, zone: ZoneInfo) -> TimeBody:
    clock = _require_clock(runtime)
    replay_end = runtime.replay_end()
    return TimeBody(
        now=_in_zone(clock.now(), zone),
        speed=clock.speed,
        paused=clock.paused,
        replay_start=_in_zone(clock.replay_start, zone),
        replay_end=None if replay_end is None else _in_zone(replay_end, zone),
    )


def _active(faults: FaultStore, zone: ZoneInfo) -> ActiveFaultsBody:
    return ActiveFaultsBody(
        faults=[_fault_view(fault, zone) for fault in faults.list_faults()],
        clouds=[_cloud_view(event, zone) for event in faults.list_clouds()],
    )


def _fault_view(fault: Fault, zone: ZoneInfo) -> FaultView:
    return FaultView(
        id=fault.id,
        string_id=fault.string_id,
        kind=fault.kind,
        factor=fault.factor,
        start=_in_zone(fault.start, zone),
        end=_in_zone(fault.end, zone),
    )


def _cloud_view(event: CloudEvent, zone: ZoneInfo) -> CloudView:
    return CloudView(
        id=event.id,
        string_ids=list(event.string_ids),
        factor=event.factor,
        start=_in_zone(event.start, zone),
        end=_in_zone(event.end, zone),
    )


def _in_zone(moment: datetime, zone: ZoneInfo) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=zone)
    return moment.astimezone(zone)
