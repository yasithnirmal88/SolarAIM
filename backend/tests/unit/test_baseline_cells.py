import random
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.repositories.telemetry import BaselineSample
from app.services.baseline.builder import build_cells

_COLOMBO = "Asia/Colombo"
# 06:00Z is 11:30 in Asia/Colombo.
_T = datetime(2026, 9, 10, 6, 0, tzinfo=UTC)
_STRING = uuid.UUID(int=1)
_OTHER = uuid.UUID(int=2)


def _sample(
    current_a: float,
    *,
    string_id: uuid.UUID = _STRING,
    at: datetime = _T,
    irradiance: float = 650.0,
) -> BaselineSample:
    return BaselineSample(string_id, at, current_a, irradiance)


def test_median_and_linear_percentiles_on_known_samples() -> None:
    samples = [_sample(float(value)) for value in range(1, 11)]

    [cell] = build_cells(samples, 100, _COLOMBO)

    assert cell.string_id == _STRING
    assert (cell.irradiance_bucket, cell.hour_of_day_local, cell.month) == (
        600,
        11,
        9,
    )
    assert cell.expected_current_a == pytest.approx(5.5)
    assert cell.p10_current_a == pytest.approx(1.9)
    assert cell.p90_current_a == pytest.approx(9.1)
    assert cell.sample_count == 10


def test_single_sample_gives_equal_median_and_percentiles() -> None:
    [cell] = build_cells([_sample(7.25)], 100, _COLOMBO)

    assert cell.expected_current_a == cell.p10_current_a == cell.p90_current_a
    assert cell.expected_current_a == 7.25
    assert cell.sample_count == 1


def test_samples_are_grouped_by_string_bucket_hour_and_month() -> None:
    samples = [
        _sample(5.0),
        _sample(6.0, irradiance=699.9),
        _sample(7.0, irradiance=700.0),
        _sample(8.0, at=_T + timedelta(minutes=30)),
        _sample(9.0, at=_T - timedelta(days=15)),
        _sample(4.0, string_id=_OTHER),
    ]

    cells = build_cells(samples, 100, _COLOMBO)

    keys = {
        (c.string_id, c.irradiance_bucket, c.hour_of_day_local, c.month): (
            c.sample_count
        )
        for c in cells
    }
    assert keys == {
        (_STRING, 600, 11, 9): 2,
        (_STRING, 700, 11, 9): 1,
        (_STRING, 600, 12, 9): 1,
        (_STRING, 600, 11, 8): 1,
        (_OTHER, 600, 11, 9): 1,
    }


def test_output_is_deterministic_when_input_order_is_shuffled() -> None:
    samples = [
        _sample(
            current_a=round(3 + step * 0.37 % 5, 3),
            string_id=_STRING if step % 2 else _OTHER,
            at=_T + timedelta(minutes=5 * (step % 24)),
            irradiance=100 + (step * 53) % 900,
        )
        for step in range(200)
    ]
    expected = build_cells(samples, 100, _COLOMBO)

    for seed in range(5):
        shuffled = samples[:]
        random.Random(seed).shuffle(shuffled)
        assert build_cells(shuffled, 100, _COLOMBO) == expected


def test_no_samples_give_no_cells() -> None:
    assert build_cells([], 100, _COLOMBO) == []
