import uuid
from datetime import datetime

from app.schemas.common import ResponseSchema


class FlagResponse(ResponseSchema):
    string_id: uuid.UUID
    fingerprint: str
    consecutive_count: int
    last_abnormal_cycle_id: uuid.UUID | None
    window_start: datetime | None
    window_end: datetime | None
