"""Abnormal outcome fingerprints and severity."""

from typing import Literal

ZERO_CURRENT = "zero_current"
LOW_CURRENT = "low_current"
HIGH_CURRENT = "high_current"

Fingerprint = Literal["zero_current", "low_current", "high_current"]
Severity = Literal["high", "medium", "low"]


def severity(
    fingerprint: Fingerprint,
    deviation_ratio: float,
    *,
    low_current_high_severity_ratio: float,
) -> Severity:
    if fingerprint == ZERO_CURRENT:
        return "high"
    if fingerprint == LOW_CURRENT:
        if deviation_ratio < low_current_high_severity_ratio:
            return "high"
        return "medium"
    return "low"
