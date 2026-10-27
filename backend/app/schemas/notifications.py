import uuid
from datetime import datetime
from typing import Literal

from app.schemas.common import ResponseSchema


class NotificationHistoryItem(ResponseSchema):
    id: uuid.UUID
    alert_id: uuid.UUID | None
    kind: Literal["alert", "digest"] = "alert"
    channel: str
    recipient: str
    status: Literal["pending", "sent", "failed"]
    attempts: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class NotificationHistoryResponse(ResponseSchema):
    items: list[NotificationHistoryItem]


class TestNotificationResult(ResponseSchema):
    recipient: str
    status: Literal["sent", "failed"]
    error: str | None = None


class TestNotificationResponse(ResponseSchema):
    results: list[TestNotificationResult]


class DigestHistoryItem(ResponseSchema):
    id: uuid.UUID
    recipient: str
    window_start: datetime
    window_end: datetime
    status: Literal["pending", "sent", "failed"]
    attempts: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class DigestHistoryResponse(ResponseSchema):
    delivery_mode: Literal["immediate", "hourly_digest"]
    items: list[DigestHistoryItem]


class SendDigestResponse(ResponseSchema):
    delivery_mode: Literal["immediate", "hourly_digest"]
    written: int
