import uuid

from pydantic import BaseModel, ConfigDict, Field


class UserResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str | None
    active: bool
    role: str
    must_change_password: bool
    receive_alert_emails: bool


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str
    email: str | None = None
    role: str
    receive_alert_emails: bool = False


class UserUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str | None = None
    active: bool | None = None
    receive_alert_emails: bool | None = None


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1)
