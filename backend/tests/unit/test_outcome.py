from datetime import datetime, timezone

import pytest

from app.core.config import Settings
from app.services.analysis.evaluator import (
    CycleReading,
    Eligible,
    EvaluationOutcome,
    outcome,
    sibling_median,
)
from app.services.analysis.fingerprints import (
    HIGH_CURRENT,
    LOW_CURRENT,
    ZERO_CURRENT,
    severity,
)
from app.services.baseline.lookup import ExpectedCurrent

UTC = timezone.utc
OBSERVED_AT = datetime(2026, 9, 1, 4, 35, tzinfo=UTC)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _expected(expected_current_a: float = 10.0) -> ExpectedCurrent:
    return ExpectedCurrent(
        expected_current_a=expected_current_a,
        p10_current_a=8.0,
        p90_current_a=12.0,
        level="string",
        confidence="high",
        sample_count=40,
        version=1,
    )


def _eligible(current_a: float, expected_current_a: float = 10.0) -> Eligible:
    return Eligible(
        reading=CycleReading(
            observed_at=OBSERVED_AT, current_a=current_a, quality="ok"
        ),
        irradiance_w_m2=400.0,
        expected=_expected(expected_current_a),
    )


def _evaluate(
    eligible: Eligible,
    sibling_currents: list[float],
    settings: Settings | None = None,
) -> EvaluationOutcome:
    cfg = settings or _settings()
    return outcome(
        eligible,
        sibling_currents,
        zero_current_a=cfg.zero_current_a,
        zero_current_sibling_min_a=cfg.zero_current_sibling_min_a,
        low_current_ratio=cfg.low_current_ratio,
        high_current_ratio=cfg.high_current_ratio,
        low_current_high_severity_ratio=cfg.low_current_high_severity_ratio,
    )


@pytest.mark.parametrize(
    ("currents", "expected_median"),
    [
        ([], None),
        ([2.0], 2.0),
        ([1.0, 3.0], 2.0),
        ([1.0, 2.0, 3.0], 2.0),
    ],
)
def test_sibling_median(currents: list[float], expected_median: float | None) -> None:
    assert sibling_median(currents) == expected_median


@pytest.mark.parametrize(
    ("actual", "expected_ratio", "outcome_kind", "fingerprint"),
    [
        (6.999, 0.6999, "abnormal", LOW_CURRENT),
        (7.0, 0.70, "normal", None),
        (14.0, 1.40, "normal", None),
        (14.001, 1.4001, "abnormal", HIGH_CURRENT),
    ],
)
def test_ratio_boundaries(
    actual: float,
    expected_ratio: float,
    outcome_kind: str,
    fingerprint: str | None,
) -> None:
    result = _evaluate(_eligible(actual), [])
    assert result.outcome == outcome_kind
    assert result.deviation_ratio == pytest.approx(expected_ratio)
    assert result.fingerprint == fingerprint
    if outcome_kind == "normal":
        assert result.severity is None
    elif fingerprint == HIGH_CURRENT:
        assert result.severity == "low"


def test_zero_current_with_sibling_median_above_threshold() -> None:
    result = _evaluate(_eligible(0.1), [1.01, 1.5])
    assert result.outcome == "abnormal"
    assert result.fingerprint == ZERO_CURRENT
    assert result.severity == "high"


def test_zero_current_not_fired_when_sibling_median_exactly_at_threshold() -> None:
    result = _evaluate(_eligible(0.1), [1.0])
    assert result.fingerprint == LOW_CURRENT
    assert result.severity == "high"


def test_zero_current_not_fired_without_siblings() -> None:
    result = _evaluate(_eligible(0.1), [])
    assert result.fingerprint == LOW_CURRENT
    assert result.severity == "high"


def test_zero_current_precedence_over_low_current() -> None:
    result = _evaluate(_eligible(0.1), [2.0])
    assert result.fingerprint == ZERO_CURRENT
    assert result.deviation_ratio == pytest.approx(0.01)


def test_string_excluded_from_siblings_by_caller() -> None:
    """Siblings are passed in without the evaluated string's current."""
    eligible = _eligible(0.1)
    with_self = [0.1, 1.01]
    without_self = [1.01]
    assert _evaluate(eligible, with_self).fingerprint == LOW_CURRENT
    assert _evaluate(eligible, without_self).fingerprint == ZERO_CURRENT


@pytest.mark.parametrize(
    ("ratio", "expected_severity"),
    [
        (0.4999, "high"),
        (0.50, "medium"),
        (0.6999, "medium"),
    ],
)
def test_low_current_severity_table(ratio: float, expected_severity: str) -> None:
    actual = ratio * 10.0
    result = _evaluate(_eligible(actual), [])
    assert result.fingerprint == LOW_CURRENT
    assert result.severity == expected_severity


def test_severity_function_matches_outcome() -> None:
    cfg = _settings()
    assert (
        severity(
            LOW_CURRENT,
            0.4999,
            low_current_high_severity_ratio=cfg.low_current_high_severity_ratio,
        )
        == "high"
    )
    assert (
        severity(
            LOW_CURRENT,
            0.50,
            low_current_high_severity_ratio=cfg.low_current_high_severity_ratio,
        )
        == "medium"
    )
    assert severity(ZERO_CURRENT, 0.0, low_current_high_severity_ratio=0.5) == "high"
    assert severity(HIGH_CURRENT, 2.0, low_current_high_severity_ratio=0.5) == "low"


def test_normal_has_ratio_without_fingerprint_or_severity() -> None:
    result = _evaluate(_eligible(8.0), [])
    assert result.outcome == "normal"
    assert result.deviation_ratio == pytest.approx(0.8)
    assert result.fingerprint is None
    assert result.severity is None
