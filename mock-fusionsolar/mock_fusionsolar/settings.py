from datetime import datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ClockSpeed = Literal[0, 1, 12, 60]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    reports_dir: Path = Path("reports")
    plant_timezone: str = "Asia/Colombo"
    default_clock_speed: ClockSpeed = 1
    # Unset means the clock starts at the first covered local day at 00:00.
    replay_start: datetime | None = None
    # Provisional: a string whose daylight peak current stays below this is
    # hinted unmonitored.
    unmonitored_hint_max_current_a: float = Field(default=1.0, ge=0)

    @field_validator("default_clock_speed", mode="before")
    @classmethod
    def clock_speed_text_is_an_int(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return value

    @field_validator("plant_timezone")
    @classmethod
    def plant_timezone_must_be_iana(cls, value: str) -> str:
        name = value.strip()
        try:
            ZoneInfo(name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("must be an IANA timezone name") from exc
        return name

    @field_validator("replay_start", mode="before")
    @classmethod
    def blank_replay_start_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


def get_settings() -> Settings:
    return Settings()
