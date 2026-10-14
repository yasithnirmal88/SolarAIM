import math
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.analysis.evaluator import (
    CycleReading,
    Eligible,
    Ineligible,
    eligibility,
)
from app.services.baseline.lookup import ExpectedCurrent, InsufficientBaseline

UTC = timezone.utc
WINDOW_START = datetime(2026, 9, 1, 4, 30, tzinfo=UTC)
WINDOW_END = WINDOW_START + timedelta(minutes=10)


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


def _reading(
    observed_at: datetime,
    current_a: float = 8.0,
    quality: str = "ok",
) -> CycleReading:
    return CycleReading(
        observed_at=observed_at, current_a=current_a, quality=quality
    )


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


_MISSING = object()


def _evaluate(
    *,
    monitored: bool = True,
    reading: CycleReading | None | object = _MISSING,
    irradiance_w_m2: float | None = 400.0,
    inverter_status: str | None = "producing",
    baseline: ExpectedCurrent | InsufficientBaseline | None = None,
    stale_tolerance_minutes: int = 15,
    eval_min_irradiance_w_m2: float = 200.0,
    zero_current_a: float = 0.2,
) -> Eligible | Ineligible:
    candidate: CycleReading | None
    if reading is _MISSING:
        candidate = _reading(WINDOW_START)
    else:
        assert isinstance(reading, CycleReading) or reading is None
        candidate = reading
    return eligibility(
        monitored=monitored,
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        reading=candidate,
        irradiance_w_m2=irradiance_w_m2,
        inverter_status=inverter_status,
        baseline=_expected() if baseline is None else baseline,
        stale_tolerance_minutes=stale_tolerance_minutes,
        eval_min_irradiance_w_m2=eval_min_irradiance_w_m2,
        zero_current_a=zero_current_a,
    )


def test_not_monitored() -> None:
    result = _evaluate(monitored=False, reading=None)
    assert isinstance(result, Ineligible)
    assert result.reason == "not_monitored"


def test_stale_when_no_reading() -> None:
    result = _evaluate(reading=None)
    assert isinstance(result, Ineligible)
    assert result.reason == "stale"


def test_no_reading_inside_window() -> None:
    result = _evaluate(reading=_reading(WINDOW_START - timedelta(minutes=15)))
    assert isinstance(result, Ineligible)
    assert result.reason == "no_reading"


def test_invalid_value_for_nan_and_negative() -> None:
    nan = _evaluate(reading=_reading(WINDOW_START, current_a=math.nan))
    negative = _evaluate(reading=_reading(WINDOW_START, current_a=-0.1))
    assert isinstance(nan, Ineligible)
    assert nan.reason == "invalid_value"
    assert isinstance(negative, Ineligible)
    assert negative.reason == "invalid_value"


def test_no_environment() -> None:
    result = _evaluate(irradiance_w_m2=None)
    assert isinstance(result, Ineligible)
    assert result.reason == "no_environment"


def test_night() -> None:
    result = _evaluate(irradiance_w_m2=199.9)
    assert isinstance(result, Ineligible)
    assert result.reason == "night"
    assert result.irradiance_w_m2 == 199.9


def test_inverter_not_producing_when_row_missing_or_not_producing() -> None:
    missing = _evaluate(inverter_status=None)
    standby = _evaluate(inverter_status="standby")
    assert isinstance(missing, Ineligible)
    assert missing.reason == "inverter_not_producing"
    assert isinstance(standby, Ineligible)
    assert standby.reason == "inverter_not_producing"


def test_insufficient_baseline_from_lookup() -> None:
    result = _evaluate(
        baseline=InsufficientBaseline(string_id=uuid.uuid4(), version=1)
    )
    assert isinstance(result, Ineligible)
    assert result.reason == "insufficient_baseline"
    assert result.baseline_level is None


def test_not_monitored_beats_stale() -> None:
    old = _reading(WINDOW_START - timedelta(hours=2))
    result = _evaluate(monitored=False, reading=old)
    assert isinstance(result, Ineligible)
    assert result.reason == "not_monitored"


def test_window_edges() -> None:
    at_start = _evaluate(reading=_reading(WINDOW_START))
    at_end = _evaluate(reading=_reading(WINDOW_END))
    at_tolerance = _evaluate(
        reading=_reading(WINDOW_START - timedelta(minutes=15))
    )
    older = _evaluate(reading=_reading(WINDOW_START - timedelta(minutes=15, seconds=1)))
    assert isinstance(at_start, Eligible)
    assert isinstance(at_end, Ineligible)
    assert at_end.reason == "no_reading"
    assert isinstance(at_tolerance, Ineligible)
    assert at_tolerance.reason == "no_reading"
    assert isinstance(older, Ineligible)
    assert older.reason == "stale"


def test_clamped_zero_amperes_is_valid() -> None:
    result = _evaluate(reading=_reading(WINDOW_START, current_a=0.0, quality="clamped"))
    assert isinstance(result, Eligible)
    assert result.reading.current_a == 0.0
    assert result.reading.quality == "clamped"


def test_irradiance_exactly_200_is_eligible() -> None:
    result = _evaluate(irradiance_w_m2=200.0)
    assert isinstance(result, Eligible)
    assert result.irradiance_w_m2 == 200.0


def test_expected_equal_to_zero_current_is_insufficient_baseline() -> None:
    result = _evaluate(baseline=_expected(0.2), zero_current_a=0.2)
    assert isinstance(result, Ineligible)
    assert result.reason == "insufficient_baseline"
    assert result.baseline_level == "string"
    assert result.baseline_confidence == "high"


def test_detection_settings_defaults_load(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "STALE_TOLERANCE_MINUTES",
        "EVAL_MIN_IRRADIANCE_W_M2",
        "ZERO_CURRENT_A",
        "ZERO_CURRENT_SIBLING_MIN_A",
        "LOW_CURRENT_RATIO",
        "HIGH_CURRENT_RATIO",
        "LOW_CURRENT_HIGH_SEVERITY_RATIO",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = _settings()

    assert settings.stale_tolerance_minutes == 15
    assert settings.eval_min_irradiance_w_m2 == 200
    assert settings.zero_current_a == 0.2
    assert settings.zero_current_sibling_min_a == 1.0
    assert settings.low_current_ratio == 0.60
    assert settings.high_current_ratio == 1.40
    assert settings.low_current_high_severity_ratio == 0.50


def test_naive_window_raises() -> None:
    with pytest.raises(ValueError):
        eligibility(
            monitored=True,
            window_start=datetime(2026, 9, 1, 4, 30),
            window_end=WINDOW_END,
            reading=_reading(WINDOW_START),
            irradiance_w_m2=400.0,
            inverter_status="producing",
            baseline=_expected(),
            stale_tolerance_minutes=15,
            eval_min_irradiance_w_m2=200.0,
            zero_current_a=0.2,
        )


def test_negative_stale_tolerance_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(stale_tolerance_minutes=-1)
