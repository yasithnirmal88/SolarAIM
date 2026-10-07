"""Reject or normalise string readings before they are stored.

Current and voltage limits are arguments. They come from provisional settings,
not from constants here. A duplicate with the same values is ``already_present``
and is not a rejection. A duplicate with different values is a ``conflict``: it
counts as a rejection and is logged with identifiers only.
"""

import logging
import math
from collections.abc import Sequence, Set
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from app.sources.dto import StringReadingDTO

logger = logging.getLogger(__name__)

# Later than source time by more than this is ``bad_time``.
FUTURE_TOLERANCE = timedelta(minutes=5)
# Current in (-0.05, 0) is meter noise and is clamped to 0.
# Exactly -0.05 is kept. Current below -0.05 is out of range.
_CLAMP_BELOW_A = -0.05

_Identity = tuple[str, datetime]


class RejectionReason(StrEnum):
    UNKNOWN_ASSET = "unknown_asset"
    BAD_TIME = "bad_time"
    MISSING_VALUE = "missing_value"
    OUT_OF_RANGE = "out_of_range"


@dataclass(frozen=True)
class ReadingRejection:
    source_asset_id: str
    observed_at: datetime
    reason: RejectionReason


@dataclass(frozen=True)
class ReadingConflict:
    source_asset_id: str
    observed_at: datetime


@dataclass(frozen=True)
class StringValidationResult:
    accepted: tuple[StringReadingDTO, ...]
    rejected: tuple[ReadingRejection, ...]
    already_present: tuple[StringReadingDTO, ...]
    conflicts: tuple[ReadingConflict, ...]

    @property
    def rejection_count(self) -> int:
        return len(self.rejected) + len(self.conflicts)


def validate_string_readings(
    readings: Sequence[StringReadingDTO],
    *,
    known_source_asset_ids: Set[str],
    source_time: datetime,
    max_current_a: float,
    max_voltage_v: float,
) -> StringValidationResult:
    accepted: list[StringReadingDTO] = []
    rejected: list[ReadingRejection] = []
    already_present: list[StringReadingDTO] = []
    conflicts: list[ReadingConflict] = []
    seen: dict[_Identity, StringReadingDTO] = {}

    for reading in readings:
        outcome = _check(
            reading,
            known_source_asset_ids=known_source_asset_ids,
            source_time=source_time,
            max_current_a=max_current_a,
            max_voltage_v=max_voltage_v,
        )
        if isinstance(outcome, ReadingRejection):
            rejected.append(outcome)
            continue
        previous = seen.get(_identity(outcome))
        if previous is None:
            seen[_identity(outcome)] = outcome
            accepted.append(outcome)
            continue
        if _same_values(previous, outcome):
            already_present.append(outcome)
            continue
        conflicts.append(
            ReadingConflict(
                source_asset_id=outcome.source_asset_id,
                observed_at=outcome.observed_at,
            )
        )
        logger.warning(
            "string reading conflict source_asset_id=%s observed_at=%s",
            outcome.source_asset_id,
            outcome.observed_at.isoformat(),
        )

    return StringValidationResult(
        accepted=tuple(accepted),
        rejected=tuple(rejected),
        already_present=tuple(already_present),
        conflicts=tuple(conflicts),
    )


def _check(
    reading: StringReadingDTO,
    *,
    known_source_asset_ids: Set[str],
    source_time: datetime,
    max_current_a: float,
    max_voltage_v: float,
) -> StringReadingDTO | ReadingRejection:
    if reading.source_asset_id not in known_source_asset_ids:
        return _rejection(reading, RejectionReason.UNKNOWN_ASSET)
    if _is_naive(reading.observed_at) or _is_future(
        reading.observed_at, source_time
    ):
        return _rejection(reading, RejectionReason.BAD_TIME)
    current_a = reading.current_a
    if current_a is None or not math.isfinite(current_a):
        return _rejection(reading, RejectionReason.MISSING_VALUE)
    if current_a < _CLAMP_BELOW_A or current_a > max_current_a:
        return _rejection(reading, RejectionReason.OUT_OF_RANGE)
    if _CLAMP_BELOW_A < current_a < 0:
        reading = reading.model_copy(
            update={"current_a": 0.0, "quality": "clamped"}
        )
    voltage_v = reading.voltage_v
    if voltage_v is not None and voltage_v > max_voltage_v:
        return _rejection(reading, RejectionReason.OUT_OF_RANGE)
    return reading


def _rejection(
    reading: StringReadingDTO, reason: RejectionReason
) -> ReadingRejection:
    return ReadingRejection(
        source_asset_id=reading.source_asset_id,
        observed_at=reading.observed_at,
        reason=reason,
    )


def _is_naive(value: datetime) -> bool:
    return value.tzinfo is None or value.utcoffset() is None


def _is_future(observed_at: datetime, source_time: datetime) -> bool:
    return observed_at > source_time + FUTURE_TOLERANCE


def _identity(reading: StringReadingDTO) -> _Identity:
    return (reading.source_asset_id, reading.observed_at.astimezone(UTC))


def _same_values(left: StringReadingDTO, right: StringReadingDTO) -> bool:
    return (
        left.current_a == right.current_a
        and left.voltage_v == right.voltage_v
        and left.quality == right.quality
        and left.source_record_id == right.source_record_id
    )
