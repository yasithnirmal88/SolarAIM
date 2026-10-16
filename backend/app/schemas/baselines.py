import uuid

from app.schemas.common import ResponseSchema


class BaselineCellResponse(ResponseSchema):
    string_id: uuid.UUID
    irradiance_bucket: int
    hour_of_day_local: int
    month: int
    version: int
    expected_current_a: float
    p10_current_a: float
    p90_current_a: float
    sample_count: int
