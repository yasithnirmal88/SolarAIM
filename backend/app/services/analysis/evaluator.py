"""Pure eligibility for one string in one cycle window.

Callers pass plain values. This module does not read settings or repositories.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.services.baseline.lookup import ExpectedCurrent, InsufficientBaseline

_PRODUCING = "producing"


@dataclass(frozen=True)
class CycleReading:
    observed_at: datetime
    current_a: float
    quality: str


@dataclass(frozen=True)
class Eligible:
    reading: CycleReading
    irradiance_w_m2: float
    expected: ExpectedCurrent


@dataclass(frozen=True)
class Ineligible:
    reason: str
    reading: CycleReading | None = None
    irradiance_w_m2: float | None = None
    baseline_level: str | None = None
    baseline_confidence: str | None = None


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"{name} must be timezone-aware")


def eligibility(
    *,
    monitored: bool,
    window_start: datetime,
    window_end: datetime,
    reading: CycleReading | None,
    irradiance_w_m2: float | None,
    inverter_status: str | None,
    baseline: ExpectedCurrent | InsufficientBaseline,
    stale_tolerance_minutes: int,
    eval_min_irradiance_w_m2: float,
    zero_current_a: float,
) -> Eligible | Ineligible:
    """First matching reason wins. A reading in the window is half-open [start, end)."""
    _require_aware(window_start, "window_start")
    _require_aware(window_end, "window_end")
    if reading is not None:
        _require_aware(reading.observed_at, "observed_at")

    if not monitored:
        return Ineligible("not_monitored", reading=reading)

    position = _reading_position(
        reading,
        window_start,
        window_end,
        timedelta(minutes=stale_tolerance_minutes),
    )
    if position == "stale":
        return Ineligible("stale", reading=reading)
    if position == "no_reading":
        return Ineligible("no_reading", reading=reading)

    assert reading is not None
    if not math.isfinite(reading.current_a) or reading.current_a < 0:
        return Ineligible("invalid_value", reading=reading)

    if irradiance_w_m2 is None:
        return Ineligible("no_environment", reading=reading)
    if irradiance_w_m2 < eval_min_irradiance_w_m2:
        return Ineligible(
            "night", reading=reading, irradiance_w_m2=irradiance_w_m2
        )

    if inverter_status != _PRODUCING:
        return Ineligible(
            "inverter_not_producing",
            reading=reading,
            irradiance_w_m2=irradiance_w_m2,
        )

    if isinstance(baseline, InsufficientBaseline) or (
        baseline.expected_current_a <= zero_current_a
    ):
        level = None if isinstance(baseline, InsufficientBaseline) else baseline.level
        confidence = (
            None
            if isinstance(baseline, InsufficientBaseline)
            else baseline.confidence
        )
        return Ineligible(
            "insufficient_baseline",
            reading=reading,
            irradiance_w_m2=irradiance_w_m2,
            baseline_level=level,
            baseline_confidence=confidence,
        )

    return Eligible(
        reading=reading,
        irradiance_w_m2=irradiance_w_m2,
        expected=baseline,
    )


def _reading_position(
    reading: CycleReading | None,
    window_start: datetime,
    window_end: datetime,
    tolerance: timedelta,
) -> str:
    """``in_window``, ``no_reading``, or ``stale``."""
    if reading is None or reading.observed_at < window_start - tolerance:
        return "stale"
    if reading.observed_at < window_start or reading.observed_at >= window_end:
        return "no_reading"
    return "in_window"
