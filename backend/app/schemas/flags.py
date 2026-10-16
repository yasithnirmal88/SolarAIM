import uuid

from app.schemas.common import ResponseSchema


class FlagResponse(ResponseSchema):
    string_id: uuid.UUID
    fingerprint: str
    consecutive_count: int
    last_abnormal_cycle_id: uuid.UUID | None
