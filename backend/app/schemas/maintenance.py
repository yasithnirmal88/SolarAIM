import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import model_validator

from app.schemas.common import RequestSchema, ResponseSchema


class MaintenanceTaskResponse(ResponseSchema):
    id: uuid.UUID
    asset_type: str
    asset_id: uuid.UUID
    alert_id: uuid.UUID | None
    title: str
    description: str | None
    assignee: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    completion_note: str | None
    due_date: date | None = None


class MaintenanceCreateRequest(RequestSchema):
    alert_id: uuid.UUID | None = None
    asset_type: Literal["plant", "inverter", "string", "panel"] | None = None
    asset_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    assignee: str | None = None
    due_date: date | None = None

    @model_validator(mode="after")
    def _exactly_one_target(self) -> "MaintenanceCreateRequest":
        from_alert = self.alert_id is not None
        from_asset = self.asset_type is not None and self.asset_id is not None
        if from_alert == from_asset:
            raise ValueError(
                "provide either alert_id or both asset_type and asset_id"
            )
        return self


class MaintenanceCompleteRequest(RequestSchema):
    note: str
