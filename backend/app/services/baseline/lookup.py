"""Expected current for one string, with fallback and confidence.

A lookup is one plant's effective cells for one cycle. Sibling and plant
aggregates are computed from that snapshot and memoised on the instance.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.application.assets import SolarString
from app.repositories.assets import AssetRepository
from app.repositories.baselines import BaselineRepository
from app.services.baseline.buckets import irradiance_bucket, local_hour, local_month
from app.services.baseline.builder import BaselineCell

Level = Literal["string", "inverter", "plant", "neighbour"]
Confidence = Literal["high", "medium", "low"]
_ExactLevel = Literal["string", "inverter", "plant"]
_EXACT_LEVELS: tuple[_ExactLevel, ...] = ("string", "inverter", "plant")
_CellKey = tuple[uuid.UUID, int, int, int]
_BucketKey = tuple[int, int, int]
_CacheKey = tuple[_ExactLevel, uuid.UUID, int, int, int]


@dataclass(frozen=True)
class ExpectedCurrent:
    expected_current_a: float
    p10_current_a: float
    p90_current_a: float
    level: Level
    confidence: Confidence
    sample_count: int
    version: int


@dataclass(frozen=True)
class InsufficientBaseline:
    string_id: uuid.UUID
    version: int | None


@dataclass(frozen=True)
class _Stats:
    expected_current_a: float
    p10_current_a: float
    p90_current_a: float
    sample_count: int


def weighted_median(pairs: Sequence[tuple[float, int]]) -> float:
    """First value, in sorted order, whose cumulative weight reaches half the total."""
    ordered = sorted(pairs, key=lambda item: item[0])
    half = sum(weight for _, weight in ordered) / 2
    cumulative = 0
    for value, weight in ordered:
        cumulative += weight
        if cumulative >= half:
            return value
    raise ValueError("weighted median of no values")


def aggregate_cells(cells: Sequence[_Stats]) -> _Stats | None:
    """Sample-count-weighted median of expected, p10, and p90. Count is the sum."""
    if not cells:
        return None
    return _Stats(
        expected_current_a=weighted_median(
            [(cell.expected_current_a, cell.sample_count) for cell in cells]
        ),
        p10_current_a=weighted_median(
            [(cell.p10_current_a, cell.sample_count) for cell in cells]
        ),
        p90_current_a=weighted_median(
            [(cell.p90_current_a, cell.sample_count) for cell in cells]
        ),
        sample_count=sum(cell.sample_count for cell in cells),
    )


def interpolate(
    lower: _Stats,
    upper: _Stats,
    irradiance: float,
    low_bucket: int,
    high_bucket: int,
    width: int,
) -> _Stats:
    """Linear blend at ``irradiance`` between the two bucket midpoints."""
    low_mid = low_bucket + width / 2
    high_mid = high_bucket + width / 2
    span = high_mid - low_mid
    weight = 0.0 if span == 0 else (irradiance - low_mid) / span
    weight = min(1.0, max(0.0, weight))

    def blend(left: float, right: float) -> float:
        return left + weight * (right - left)

    return _Stats(
        blend(lower.expected_current_a, upper.expected_current_a),
        blend(lower.p10_current_a, upper.p10_current_a),
        blend(lower.p90_current_a, upper.p90_current_a),
        min(lower.sample_count, upper.sample_count),
    )


def _confidence(level: Level, sample_count: int, min_samples: int) -> Confidence:
    if level == "string" and sample_count >= 3 * min_samples:
        return "high"
    if level == "string" or level == "inverter":
        return "medium"
    return "low"


def _result(
    stats: _Stats, level: Level, min_samples: int, version: int
) -> ExpectedCurrent:
    return ExpectedCurrent(
        expected_current_a=stats.expected_current_a,
        p10_current_a=stats.p10_current_a,
        p90_current_a=stats.p90_current_a,
        level=level,
        confidence=_confidence(level, stats.sample_count, min_samples),
        sample_count=stats.sample_count,
        version=version,
    )


class _Snapshot:
    """Monitored strings and effective cells. Aggregates are memoised here."""

    def __init__(
        self,
        cells: Sequence[BaselineCell],
        monitored: Sequence[tuple[uuid.UUID, uuid.UUID]],
        *,
        timezone: str,
        bucket_width: int,
        min_samples: int,
        version: int | None,
    ) -> None:
        self._timezone = timezone
        self._bucket_width = bucket_width
        self._min_samples = min_samples
        self._version = version
        self._inverters = dict(monitored)
        self._exact: dict[_CellKey, _Stats] = {}
        self._by_bucket: dict[_BucketKey, list[tuple[uuid.UUID, _Stats]]] = {}
        self._cache: dict[_CacheKey, _Stats | None] = {}
        for cell in cells:
            if cell.string_id not in self._inverters:
                continue
            stats = _Stats(
                cell.expected_current_a,
                cell.p10_current_a,
                cell.p90_current_a,
                cell.sample_count,
            )
            key = (cell.irradiance_bucket, cell.hour_of_day_local, cell.month)
            self._exact[(cell.string_id, *key)] = stats
            self._by_bucket.setdefault(key, []).append((cell.string_id, stats))

    def expected(
        self,
        string_id: uuid.UUID,
        observed_at: datetime,
        irradiance: float | None,
    ) -> ExpectedCurrent | InsufficientBaseline:
        version = self._version
        if string_id not in self._inverters or irradiance is None or version is None:
            return InsufficientBaseline(string_id, version)
        hour = local_hour(observed_at, self._timezone)
        month = local_month(observed_at, self._timezone)
        bucket = irradiance_bucket(irradiance, self._bucket_width)
        for level in _EXACT_LEVELS:
            stats = self._at(level, string_id, bucket, hour, month)
            if stats is not None:
                return _result(stats, level, self._min_samples, version)
        neighbour = self._neighbour(string_id, bucket, hour, month, irradiance)
        if neighbour is not None:
            return _result(neighbour, "neighbour", self._min_samples, version)
        return InsufficientBaseline(string_id, version)

    def _neighbour(
        self,
        string_id: uuid.UUID,
        bucket: int,
        hour: int,
        month: int,
        irradiance: float,
    ) -> _Stats | None:
        low = bucket - self._bucket_width
        high = bucket + self._bucket_width
        for level in _EXACT_LEVELS:
            left = self._at(level, string_id, low, hour, month)
            right = self._at(level, string_id, high, hour, month)
            if left is not None and right is not None:
                return interpolate(
                    left, right, irradiance, low, high, self._bucket_width
                )
            if left is not None:
                return left
            if right is not None:
                return right
        return None

    def _at(
        self,
        level: _ExactLevel,
        string_id: uuid.UUID,
        bucket: int,
        hour: int,
        month: int,
    ) -> _Stats | None:
        cache_key = (level, string_id, bucket, hour, month)
        if cache_key in self._cache:
            return self._cache[cache_key]
        stats = self._compute(level, string_id, bucket, hour, month)
        self._cache[cache_key] = stats
        return stats

    def _compute(
        self,
        level: _ExactLevel,
        string_id: uuid.UUID,
        bucket: int,
        hour: int,
        month: int,
    ) -> _Stats | None:
        if level == "string":
            stats = self._exact.get((string_id, bucket, hour, month))
            if stats is None or stats.sample_count < self._min_samples:
                return None
            return stats
        inverter_id = self._inverters[string_id]
        chosen: list[_Stats] = []
        for other_id, stats in self._by_bucket.get((bucket, hour, month), ()):
            if other_id == string_id or stats.sample_count < self._min_samples:
                continue
            if level == "inverter" and self._inverters[other_id] != inverter_id:
                continue
            chosen.append(stats)
        return aggregate_cells(chosen)


def _monitored_strings(
    assets: AssetRepository, plant_id: uuid.UUID
) -> list[SolarString]:
    return [
        solar_string
        for inverter in assets.list_inverters(plant_id)
        for solar_string in assets.list_strings(inverter.id)
        if solar_string.monitored
    ]


def _load_snapshot(
    session: Session, plant_id: uuid.UUID, settings: Settings
) -> _Snapshot:
    assets = AssetRepository(session)
    plant = assets.get_plant(plant_id)
    if plant is None:
        raise ValueError(f"plant {plant_id} does not exist")
    monitored = _monitored_strings(assets, plant_id)
    profiles = BaselineRepository(session).list_effective(
        [solar_string.id for solar_string in monitored]
    )
    version = max((profile.version for profile in profiles), default=None)
    cells = [
        BaselineCell(
            string_id=profile.string_id,
            irradiance_bucket=profile.irradiance_bucket,
            hour_of_day_local=profile.hour_of_day_local,
            month=profile.month,
            expected_current_a=profile.expected_current_a,
            p10_current_a=profile.p10_current_a,
            p90_current_a=profile.p90_current_a,
            sample_count=profile.sample_count,
        )
        for profile in profiles
        if profile.version == version
    ]
    return _Snapshot(
        cells,
        [(solar_string.id, solar_string.inverter_id) for solar_string in monitored],
        timezone=plant.timezone,
        bucket_width=settings.baseline_irradiance_bucket_w_m2,
        min_samples=settings.baseline_min_samples,
        version=version,
    )


class BaselineLookup:
    """Effective baseline for one plant, loaded once and reused for the cycle."""

    def __init__(
        self, application_session: Session, plant_id: uuid.UUID, settings: Settings
    ) -> None:
        self._snapshot = _load_snapshot(application_session, plant_id, settings)

    @classmethod
    def from_cells(
        cls,
        cells: Sequence[BaselineCell],
        monitored: Sequence[tuple[uuid.UUID, uuid.UUID]],
        *,
        timezone: str,
        bucket_width: int,
        min_samples: int,
        version: int | None,
    ) -> "BaselineLookup":
        """In-memory snapshot. ``monitored`` is ``(string_id, inverter_id)``."""
        lookup = object.__new__(cls)
        lookup._snapshot = _Snapshot(
            cells,
            monitored,
            timezone=timezone,
            bucket_width=bucket_width,
            min_samples=min_samples,
            version=version,
        )
        return lookup

    def expected(
        self,
        string_id: uuid.UUID,
        observed_at: datetime,
        irradiance: float | None,
    ) -> ExpectedCurrent | InsufficientBaseline:
        return self._snapshot.expected(string_id, observed_at, irradiance)
