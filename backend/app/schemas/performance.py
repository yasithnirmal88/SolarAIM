import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class StringLossResponse(BaseModel):
    string_id: uuid.UUID
    string_code: str
    inverter_code: str
    lost_kwh: float
    low_minutes: float
    worst_ratio: float | None
    lost_lkr: float | None = Field(description="null when no tariff is configured")


class DayPerformanceResponse(BaseModel):
    date: date
    yield_kwh: float | None
    insolation_kwh_m2: float | None
    pr: float | None = Field(description="E / (P_dc x H); null with pr_note when it cannot be computed")
    pr_note: Literal["capacity_unset", "no_yield", "no_irradiance"] | None
    expected_kwh: float | None
    lost_kwh: float | None
    lost_lkr: float | None
    loss_note: Literal["no_string_readings", "no_irradiance", "no_baseline"] | None
    judged_readings: int
    string_readings: int
    strings: list[StringLossResponse]


class PerformanceResponse(BaseModel):
    plant_id: uuid.UUID
    plant_name: str
    timezone: str
    first_day: date
    end_day: date = Field(description="exclusive")
    tariff_lkr_per_kwh: float | None
    dc_capacity_kwp: float | None
    low_current_ratio: float
    days: list[DayPerformanceResponse]
