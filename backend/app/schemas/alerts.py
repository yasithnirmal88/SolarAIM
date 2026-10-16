import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import RequestSchema, ResponseSchema
from app.schemas.evaluations import EvaluationResponse


class AlertResponse(ResponseSchema):
    id: uuid.UUID
    string_id: uuid.UUID
    fingerprint: str
    status: str
    severity: str
    first_detected_at: datetime
    confirmed_at: datetime
    last_seen_at: datetime
    recovered_at: datetime | None
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    resolution_note: str | None


class AlertDetailResponse(AlertResponse):
    timeline: list[EvaluationResponse] = Field(default_factory=list)


class AlertResolveRequest(RequestSchema):
    note: str
