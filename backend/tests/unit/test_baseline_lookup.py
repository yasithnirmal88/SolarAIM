import uuid
from datetime import UTC, datetime

import pytest

from app.services.baseline.builder import BaselineCell
from app.services.baseline.lookup import (
    BaselineLookup,
    ExpectedCurrent,
    InsufficientBaseline,
    weighted_median,
)

_TZ = "Asia/Colombo"
# 06:00Z is 11:30 in Asia/Colombo: hour 11, month 9.
_AT = datetime(2026, 9, 10, 6, 0, tzinfo=UTC)
_WIDTH = 100
_MIN = 4
_SUBJECT = uuid.UUID(int=1)
_SIBLING_A = uuid.UUID(int=2)
_SIBLING_B = uuid.UUID(int=3)
_OTHER = uuid.UUID(int=4)
_INVERTER = uuid.UUID(int=10)
_OTHER_INVERTER = uuid.UUID(int=11)


def _cell(
    string_id: uuid.UUID,
    expected: float,
    *,
    count: int,
    bucket: int = 600,
    p10: float | None = None,
    p90: float | None = None,
) -> BaselineCell:
    return BaselineCell(
        string_id=string_id,
        irradiance_bucket=bucket,
        hour_of_day_local=11,
        month=9,
        expected_current_a=expected,
        p10_current_a=expected if p10 is None else p10,
        p90_current_a=expected if p90 is None else p90,
        sample_count=count,
    )


def _lookup(
    cells: list[BaselineCell],
    monitored: list[tuple[uuid.UUID, uuid.UUID]],
    *,
    version: int | None = 1,
    min_samples: int = _MIN,
) -> BaselineLookup:
    return BaselineLookup.from_cells(
        cells,
        monitored,
        timezone=_TZ,
        bucket_width=_WIDTH,
        min_samples=min_samples,
        version=version,
    )


def _expect(
    string_id: uuid.UUID,
    lookup: BaselineLookup,
    irradiance: float | None = 650.0,
) -> ExpectedCurrent | InsufficientBaseline:
    return lookup.expected(string_id, _AT, irradiance)


def test_weighted_median_reaches_half_the_weight() -> None:
    assert weighted_median([(10.0, 1), (30.0, 3)]) == 30.0
    assert weighted_median([(10.0, 5), (30.0, 5)]) == 10.0


def test_string_level_is_high_confidence_at_three_times_minimum() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 8.5, count=3 * _MIN, p10=7.0, p90=9.0)],
        [(_SUBJECT, _INVERTER)],
    )

    result = _expect(_SUBJECT, lookup)

    assert result == ExpectedCurrent(
        expected_current_a=8.5,
        p10_current_a=7.0,
        p90_current_a=9.0,
        level="string",
        confidence="high",
        sample_count=3 * _MIN,
        version=1,
    )


def test_string_level_is_medium_confidence_below_three_times_minimum() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 3.0, count=_MIN, p10=2.0, p90=4.0)],
        [(_SUBJECT, _INVERTER)],
    )

    result = _expect(_SUBJECT, lookup)

    assert result == ExpectedCurrent(
        expected_current_a=3.0,
        p10_current_a=2.0,
        p90_current_a=4.0,
        level="string",
        confidence="medium",
        sample_count=_MIN,
        version=1,
    )


def test_inverter_level_uses_uneven_weighted_median_and_excludes_itself() -> None:
    # Count 2 is below the minimum. Counting it would pick 40 instead of 10.
    lookup = _lookup(
        [
            _cell(_SUBJECT, 100.0, count=2, p10=0.0, p90=1000.0),
            _cell(_SIBLING_A, 10.0, count=12, p10=50.0, p90=60.0),
            _cell(_SIBLING_B, 40.0, count=12, p10=5.0, p90=80.0),
        ],
        [
            (_SUBJECT, _INVERTER),
            (_SIBLING_A, _INVERTER),
            (_SIBLING_B, _INVERTER),
        ],
        min_samples=12,
    )

    result = _expect(_SUBJECT, lookup)

    assert result == ExpectedCurrent(
        expected_current_a=10.0,
        p10_current_a=5.0,
        p90_current_a=60.0,
        level="inverter",
        confidence="medium",
        sample_count=24,
        version=1,
    )


def test_plant_level_uses_other_inverters_only_when_siblings_do_not_qualify() -> None:
    lookup = _lookup(
        [
            _cell(_SIBLING_A, 99.0, count=1),
            _cell(_OTHER, 7.0, count=5, p10=6.0, p90=8.0),
        ],
        [
            (_SUBJECT, _INVERTER),
            (_SIBLING_A, _INVERTER),
            (_OTHER, _OTHER_INVERTER),
        ],
    )

    result = _expect(_SUBJECT, lookup)

    assert result == ExpectedCurrent(
        expected_current_a=7.0,
        p10_current_a=6.0,
        p90_current_a=8.0,
        level="plant",
        confidence="low",
        sample_count=5,
        version=1,
    )


def test_neighbour_uses_the_only_adjacent_bucket() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 10.0, count=9, bucket=400, p10=4.0, p90=16.0)],
        [(_SUBJECT, _INVERTER)],
    )

    result = _expect(_SUBJECT, lookup, 500.0)

    assert result == ExpectedCurrent(
        expected_current_a=10.0,
        p10_current_a=4.0,
        p90_current_a=16.0,
        level="neighbour",
        confidence="low",
        sample_count=9,
        version=1,
    )


def test_neighbour_interpolates_between_bucket_midpoints() -> None:
    # Bucket 500 (irradiance 500). Neighbours 400 and 600, midpoints 450 and 650.
    # Weight = (500 - 450) / (650 - 450) = 0.25.
    lookup = _lookup(
        [
            _cell(_SUBJECT, 10.0, count=9, bucket=400, p10=4.0, p90=16.0),
            _cell(_SUBJECT, 30.0, count=5, bucket=600, p10=12.0, p90=40.0),
        ],
        [(_SUBJECT, _INVERTER)],
    )

    result = _expect(_SUBJECT, lookup, 500.0)

    assert result == ExpectedCurrent(
        expected_current_a=15.0,
        p10_current_a=6.0,
        p90_current_a=22.0,
        level="neighbour",
        confidence="low",
        sample_count=5,
        version=1,
    )


def test_neighbour_at_inverter_level_when_the_string_has_no_adjacent_cell() -> None:
    lookup = _lookup(
        [
            _cell(_SIBLING_A, 10.0, count=8, bucket=400, p10=4.0, p90=16.0),
            _cell(_SIBLING_A, 30.0, count=4, bucket=600, p10=12.0, p90=40.0),
        ],
        [(_SUBJECT, _INVERTER), (_SIBLING_A, _INVERTER)],
    )

    result = _expect(_SUBJECT, lookup, 500.0)

    assert result == ExpectedCurrent(
        expected_current_a=15.0,
        p10_current_a=6.0,
        p90_current_a=22.0,
        level="neighbour",
        confidence="low",
        sample_count=4,
        version=1,
    )


def test_insufficient_when_no_cell_matches() -> None:
    lookup = _lookup([], [(_SUBJECT, _INVERTER)])

    assert _expect(_SUBJECT, lookup) == InsufficientBaseline(_SUBJECT, 1)


def test_insufficient_when_there_is_no_effective_version() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 8.0, count=20)],
        [(_SUBJECT, _INVERTER)],
        version=None,
    )

    assert _expect(_SUBJECT, lookup) == InsufficientBaseline(_SUBJECT, None)


def test_insufficient_for_an_unknown_string() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 8.0, count=20)],
        [(_SUBJECT, _INVERTER)],
    )

    assert _expect(_OTHER, lookup) == InsufficientBaseline(_OTHER, 1)


def test_insufficient_when_irradiance_is_missing() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 8.0, count=20)],
        [(_SUBJECT, _INVERTER)],
    )

    assert _expect(_SUBJECT, lookup, None) == InsufficientBaseline(_SUBJECT, 1)


def test_naive_observed_at_raises() -> None:
    lookup = _lookup(
        [_cell(_SUBJECT, 8.0, count=20)],
        [(_SUBJECT, _INVERTER)],
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        lookup.expected(_SUBJECT, datetime(2026, 9, 10, 6, 0), 650.0)
