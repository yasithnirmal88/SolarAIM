"""Shared API schema types: error envelope, pagination, request base."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class RequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=False)


class ErrorBody(ResponseSchema):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorEnvelope(ResponseSchema):
    error: ErrorBody


class Page(ResponseSchema, Generic[T]):
    items: list[T]
    total: int
    limit: int = Field(ge=0)
    offset: int = Field(ge=0)
