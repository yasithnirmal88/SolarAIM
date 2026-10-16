import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import RequestSchema, ResponseSchema


class LoginRequest(RequestSchema):
    username: str
    password: str


class TokenResponse(ResponseSchema):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class MeResponse(ResponseSchema):
    id: uuid.UUID
    username: str
    email: str | None
    active: bool
