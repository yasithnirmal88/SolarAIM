from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SourceAsset(BaseModel):
    kind: Literal["plant", "inverter", "string"]
    source_key: str
    source_asset_id: str
    parent_source_asset_id: str | None
    code: str
    name: str
    monitored_hint: bool | None = None
    extra: dict[str, str] = {}


class StringReadingDTO(BaseModel):
    source_asset_id: str
    observed_at: datetime
    current_a: float | None
    voltage_v: float | None
    source_record_id: str | None = None
    quality: Literal["ok", "clamped", "estimated"] = "ok"


class InverterReadingDTO(BaseModel):
    source_asset_id: str
    observed_at: datetime
    active_power_kw: float | None
    status_text: str | None
    daily_energy_kwh: float | None
    internal_temp_c: float | None


class EnvironmentReadingDTO(BaseModel):
    plant_source_asset_id: str
    observed_at: datetime
    irradiance_w_m2: float | None
    ambient_temp_c: float | None
    module_temp_c: float | None
    wind_speed_ms: float | None


class PlantReadingDTO(BaseModel):
    source_asset_id: str
    observed_at: datetime
    active_power_kw: float | None
    daily_yield_kwh: float | None
    total_yield_kwh: float | None


class SourceBatch(BaseModel):
    source_key: str
    window_start: datetime
    window_end: datetime
    source_time: datetime
    strings: list[StringReadingDTO]
    inverters: list[InverterReadingDTO]
    environment: list[EnvironmentReadingDTO]
    plant: list[PlantReadingDTO] = []


class SourceHealth(BaseModel):
    ok: bool
    source_time: datetime | None
