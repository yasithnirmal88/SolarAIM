import uuid
from datetime import date, datetime
from typing import Literal

from app.schemas.common import ResponseSchema


class StringReadingPoint(ResponseSchema):
    observed_at: datetime
    current_a: float
    voltage_v: float | None
    quality: str
    expected_current_a: float | None = None
    deviation_ratio: float | None = None


class EnvironmentReadingPoint(ResponseSchema):
    observed_at: datetime
    irradiance_w_m2: float | None
    ambient_temp_c: float | None
    module_temp_c: float | None
    wind_speed_ms: float | None


class PlantReadingResponse(ResponseSchema):
    observed_at: datetime | None
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None


class PlantReadingHistoryPoint(ResponseSchema):
    observed_at: datetime
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None


class LatestStringReading(ResponseSchema):
    string_id: uuid.UUID
    observed_at: datetime
    current_a: float
    voltage_v: float | None
    quality: str
    expected_current_a: float | None = None
    deviation_ratio: float | None = None


class DailyYieldPoint(ResponseSchema):
    date: date
    yield_kwh: float


class StringSnapshotResponse(ResponseSchema):
    """Per-string values for the heatmap and the Overview string matrix.

    ``live``: the latest reading per string (at least one has a ratio).
    ``last_daylight``: no latest reading can be judged (night, low
    irradiance, or no baseline cell for the hour); ``items`` are the most
    recent daylight cycle within seven days that had baseline coverage and
    ``as_of`` is its time. ``none``: nothing to show.
    """

    state: Literal["live", "last_daylight", "none"]
    reason: Literal["outside_daylight", "no_baseline_for_hour"] | None
    as_of: datetime | None
    latest_observed_at: datetime | None
    latest_irradiance_w_m2: float | None
    items: list[LatestStringReading]
