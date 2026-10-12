from datetime import UTC, datetime

import pytest

from app.services.baseline.buckets import (
    irradiance_bucket,
    local_hour,
    local_month,
)

_COLOMBO = "Asia/Colombo"


@pytest.mark.parametrize(
    ("irradiance", "expected"),
    [
        (99.9, 0),
        (100, 100),
        (100.1, 100),
        (0, 0),
        (-0.1, 0),
        (-50, 0),
        (1200, 1200),
        (1200.1, 1200),
        (1300, 1300),
    ],
)
def test_irradiance_bucket_edges(irradiance: float, expected: int) -> None:
    assert irradiance_bucket(irradiance, 100) == expected


def test_local_hour_crosses_to_next_day_at_colombo_midnight() -> None:
    # 18:30Z is 00:00 the next calendar day in Asia/Colombo (UTC+05:30, no DST).
    at_midnight = datetime(2026, 8, 27, 18, 30, tzinfo=UTC)
    minute_before = datetime(2026, 8, 27, 18, 29, tzinfo=UTC)

    assert local_hour(at_midnight, _COLOMBO) == 0
    assert local_hour(minute_before, _COLOMBO) == 23


def test_local_month_rolls_over_at_colombo_midnight() -> None:
    # 2026-08-31 18:30Z is 2026-09-01 00:00 in Asia/Colombo.
    at_midnight = datetime(2026, 8, 31, 18, 30, tzinfo=UTC)
    minute_before = datetime(2026, 8, 31, 18, 29, tzinfo=UTC)

    assert local_month(at_midnight, _COLOMBO) == 9
    assert local_hour(at_midnight, _COLOMBO) == 0
    assert local_month(minute_before, _COLOMBO) == 8
    assert local_hour(minute_before, _COLOMBO) == 23


def test_naive_datetime_raises() -> None:
    observed_at = datetime(2026, 8, 27, 18, 30)

    with pytest.raises(ValueError):
        local_hour(observed_at, _COLOMBO)
    with pytest.raises(ValueError):
        local_month(observed_at, _COLOMBO)
