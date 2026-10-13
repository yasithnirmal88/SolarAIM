"""Pure eligibility and outcome for one string in one cycle window.

Callers pass plain values. This module does not read settings or repositories.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.services.analysis.fingerprints import (
    HIGH_CURRENT,
    LOW_CURRENT,
    ZERO_CURRENT,
    severity,
)
from app.services.baseline.lookup import ExpectedCurrent, InsufficientBaseline

OutcomeKind = Literal["normal", "abnormal"]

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


@dataclass(frozen=True)
class EvaluationOutcome:
    outcome: OutcomeKind
    deviation_ratio: float
    fingerprint: str | None = None
    severity: str | None = None


def sibling_median(currents: Sequence[float]) -> float | None:
    """Median of sibling string currents; ``None`` when there are no siblings."""
    if not currents:
        return None
    ordered = sorted(currents)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def outcome(
    eligible: Eligible,
    sibling_currents: Sequence[float],
    *,
    zero_current_a: float,
    zero_current_sibling_min_a: float,
    low_current_ratio: float,
    high_current_ratio: float,
    low_current_high_severity_ratio: float,
) -> EvaluationOutcome:
    """Classify an eligible reading. Precedence: zero, low, high, then normal."""
    actual = eligible.reading.current_a
    expected = eligible.expected.expected_current_a
    ratio = actual / expected
    median = sibling_median(sibling_currents)

    if (
        actual <= zero_current_a
        and median is not None
        and median > zero_current_sibling_min_a
    ):
        return EvaluationOutcome(
            outcome="abnormal",
            deviation_ratio=ratio,
            fingerprint=ZERO_CURRENT,
            severity=severity(
                ZERO_CURRENT,
                ratio,
                low_current_high_severity_ratio=low_current_high_severity_ratio,
            ),
        )
    if ratio < low_current_ratio:
        return EvaluationOutcome(
            outcome="abnormal",
            deviation_ratio=ratio,
            fingerprint=LOW_CURRENT,
            severity=severity(
                LOW_CURRENT,
                ratio,
                low_current_high_severity_ratio=low_current_high_severity_ratio,
            ),
        )
    if ratio > high_current_ratio:
        return EvaluationOutcome(
            outcome="abnormal",
            deviation_ratio=ratio,
            fingerprint=HIGH_CURRENT,
            severity=severity(
                HIGH_CURRENT,
                ratio,
                low_current_high_severity_ratio=low_current_high_severity_ratio,
            ),
        )
    return EvaluationOutcome(outcome="normal", deviation_ratio=ratio)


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
