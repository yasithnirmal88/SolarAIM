import uuid
from datetime import datetime

from app.schemas.common import RequestSchema, ResponseSchema


class PlantResponse(ResponseSchema):
    id: uuid.UUID
    code: str
    name: str
    timezone: str
    active: bool
    source_key: str | None


class LastCycleSummary(ResponseSchema):
    id: uuid.UUID
    status: str
    window_start: datetime
    window_end: datetime


class PlantDetailResponse(PlantResponse):
    string_count: int
    monitored_count: int
    open_alert_count: int
    last_cycle: LastCycleSummary | None


class InverterResponse(ResponseSchema):
    id: uuid.UUID
    plant_id: uuid.UUID
    code: str
    name: str
    logger_code: str | None
    active: bool


class StringResponse(ResponseSchema):
    id: uuid.UUID
    inverter_id: uuid.UUID
    code: str
    name: str
    input_index: int
    mppt_group: int | None
    monitored: bool
    active: bool


class StringMonitoredPatch(RequestSchema):
    monitored: bool
