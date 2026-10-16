"""Timezone-aware datetime query and body fields."""

from pydantic import AwareDatetime, ConfigDict, Field

from app.schemas.common import RequestSchema


class TimeRangeQuery(RequestSchema):
    """Half-open range ``[from, to)``; both bounds must be timezone-aware."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_: AwareDatetime = Field(alias="from")
    to: AwareDatetime
