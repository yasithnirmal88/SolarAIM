import uuid
from datetime import datetime
from typing import Any

from app.schemas.common import ResponseSchema


class EvaluationResponse(ResponseSchema):
    id: uuid.UUID
    string_id: uuid.UUID
    cycle_id: uuid.UUID
    observed_at: datetime | None
    actual_current_a: float | None
    expected_current_a: float | None
    deviation_ratio: float | None
    irradiance_w_m2: float | None
    baseline_level: str | None
    baseline_confidence: str | None
    outcome: str
    fingerprint: str | None
    ineligibility_reason: str | None
    severity: str | None
    evaluated_at: datetime
    context_json: dict[str, Any] | None = None
