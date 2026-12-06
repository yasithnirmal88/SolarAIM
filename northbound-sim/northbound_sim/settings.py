"""Simulator settings. Every variable is prefixed ``NB_SIM_``.

The credentials are fake demo values for this simulator only. They are not a
Huawei account and must never be a real one.
"""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NB_SIM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    reports_dir: Path = Path("reports")
    plant_timezone: str = "Asia/Colombo"
    # API account the simulator accepts on /thirdData/login (userName / systemCode).
    user_name: SecretStr = SecretStr("solaraim-nb-demo")
    system_code: SecretStr = SecretStr("demo-system-code")
    # Huawei plant codes look like "NE=<digits>". The reports do not carry one,
    # so this is a synthetic value. The plant name comes from the reports.
    plant_code: str = "NE=33000001"
    plant_capacity_kwp: float | None = None
    plant_address: str | None = None
    # Unset: 12:00 plant-local on the last day that has data (capped at the
    # last row). Set an ISO-8601 time to start somewhere else.
    clock_start: datetime | None = None
    # Simulated seconds per wall-clock second. 0 pauses the clock.
    clock_speed: float = Field(default=1.0, ge=0, le=3600)
    # Section 3.2.2.1: a token is valid for 30 minutes; each call extends it.
    token_ttl_seconds: float = Field(default=1800, gt=0)
    # Section 4.2 / 7.1 call limits. Off by default so a demo is not throttled;
    # on, an over-limit call returns failCode 407 like the real service.
    enforce_limits: bool = False
    # FAQ 8.4: the service usually returns collected data within 5 minutes.
    # Rows newer than (now - delay) are withheld. 0 serves rows immediately.
    data_delay_seconds: float = Field(default=0, ge=0)
    # /sim/* control endpoints (clock, fault injection, call log).
    control_enabled: bool = True

    @field_validator("plant_timezone")
    @classmethod
    def plant_timezone_must_be_iana(cls, value: str) -> str:
        name = value.strip()
        try:
            ZoneInfo(name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("must be an IANA timezone name") from exc
        return name

    @field_validator("clock_start", "plant_capacity_kwp", "plant_address", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


def get_settings() -> Settings:
    return Settings()
