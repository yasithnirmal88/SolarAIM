from typing import Any, Literal

from app.schemas.common import RequestSchema, ResponseSchema


ConfigurationCategory = Literal[
    "detection", "baseline", "ingestion", "notifications", "economics"
]


class ConfigurationItem(ResponseSchema):
    key: str
    value: Any


class ConfigurationCategoryResponse(ResponseSchema):
    category: ConfigurationCategory
    items: list[ConfigurationItem]


class ConfigurationUpdateRequest(RequestSchema):
    value: Any
