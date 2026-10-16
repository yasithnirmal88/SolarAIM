import uuid
from datetime import datetime

from app.schemas.common import ResponseSchema


class IngestionCycleResponse(ResponseSchema):
    id: uuid.UUID
    source_key: str
    window_start: datetime
    window_end: datetime
    started_at: datetime
    finished_at: datetime | None
    status: str
    readings_received: int
    readings_stored: int
    readings_rejected: int
    error_summary: str | None


class EvaluationCounts(ResponseSchema):
    normal: int
    abnormal: int
    ineligible: int


class IngestionCycleDetailResponse(IngestionCycleResponse):
    evaluation_counts: EvaluationCounts
