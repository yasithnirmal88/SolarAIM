"""In-memory adapter for tests, fed from DTO-shaped JSON fixtures.

``assets.json`` is a list of ``SourceAsset``. ``readings.json`` holds
``source_time`` and the ``strings``, ``inverters``, ``environment``, and
``plant`` rows that every window is cut from.
"""

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from app.sources.base import SourceContractError
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    PlantReadingDTO,
    SourceAsset,
    SourceBatch,
    SourceHealth,
    StringReadingDTO,
)

DEFAULT_FIXTURES_DIR = (
    Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "sources"
)

_HISTORY_CHUNK = timedelta(days=1)


class _Readings(BaseModel):
    source_time: datetime
    strings: list[StringReadingDTO]
    inverters: list[InverterReadingDTO]
    environment: list[EnvironmentReadingDTO]
    plant: list[PlantReadingDTO]


def _inside[Row: (
    StringReadingDTO,
    InverterReadingDTO,
    EnvironmentReadingDTO,
    PlantReadingDTO,
)](rows: list[Row], start: datetime, end: datetime) -> list[Row]:
    return [row.model_copy() for row in rows if start <= row.observed_at < end]


class FakeSourceClient:
    source_key = "fake"

    def __init__(self, fixtures_dir: Path = DEFAULT_FIXTURES_DIR) -> None:
        try:
            self._assets = TypeAdapter(list[SourceAsset]).validate_json(
                (fixtures_dir / "assets.json").read_bytes()
            )
            self._readings = _Readings.model_validate_json(
                (fixtures_dir / "readings.json").read_bytes()
            )
        except (OSError, ValueError) as error:
            raise SourceContractError(
                f"fake fixtures in {fixtures_dir} are unreadable"
            ) from error

    def fetch_assets(self) -> list[SourceAsset]:
        return [asset.model_copy(deep=True) for asset in self._assets]

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        readings = self._readings
        return SourceBatch(
            source_key=self.source_key,
            window_start=window_start,
            window_end=window_end,
            source_time=readings.source_time,
            strings=_inside(readings.strings, window_start, window_end),
            inverters=_inside(readings.inverters, window_start, window_end),
            environment=_inside(readings.environment, window_start, window_end),
            plant=_inside(readings.plant, window_start, window_end),
        )

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        chunk_start = start
        while chunk_start < end:
            chunk_end = min(chunk_start + _HISTORY_CHUNK, end)
            yield self.fetch_readings(chunk_start, chunk_end)
            chunk_start = chunk_end

    def health(self) -> SourceHealth:
        return SourceHealth(ok=True, source_time=self._readings.source_time)
