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
    shelved: bool = Field(
        default=False, description="True while shelved_until is in the future."
    )
    shelved_until: datetime | None = None
    shelved_by: uuid.UUID | None = None
    shelved_at: datetime | None = None


class AlertGroupResponse(ResponseSchema):
    """Alerts on one string with one fingerprint (type)."""

    string_id: uuid.UUID
    fingerprint: str
    count: int
    active_count: int
    severity: str = Field(description="Highest severity in the group.")
    first_detected_at: datetime
    last_seen_at: datetime
    latest: AlertResponse


class AlertDetailResponse(AlertResponse):
    timeline: list[EvaluationResponse] = Field(default_factory=list)


class AlertResolveRequest(RequestSchema):
    note: str
