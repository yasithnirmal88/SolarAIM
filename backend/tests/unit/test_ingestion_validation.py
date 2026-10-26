import logging
import math
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.services.ingestion.normalization import (
    default_inverter_status_map,
    inverter_status_map,
    normalize_inverter_reading,
    normalize_status_text,
)
from app.services.ingestion.validation import (
    StringValidationResult,
    validate_string_readings,
)
from app.sources.dto import InverterReadingDTO, StringReadingDTO

_ASSET = "BN2531044120:PV1"
_KNOWN = frozenset({_ASSET})
_SOURCE_TIME = datetime(2026, 9, 28, 8, 0, tzinfo=UTC)
_OBSERVED = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
_MAX_CURRENT_A = 30
_MAX_VOLTAGE_V = 1500


def _string(**overrides: object) -> StringReadingDTO:
    values: dict[str, object] = {
        "source_asset_id": _ASSET,
        "observed_at": _OBSERVED,
        "current_a": 8.5,
        "voltage_v": 720.0,
    }
    values.update(overrides)
    return StringReadingDTO(**values)


def _validate(readings: list[StringReadingDTO]) -> StringValidationResult:
    return validate_string_readings(
        readings,
        known_source_asset_ids=_KNOWN,
        source_time=_SOURCE_TIME,
        max_current_a=_MAX_CURRENT_A,
        max_voltage_v=_MAX_VOLTAGE_V,
    )


def _inverter(**overrides: object) -> InverterReadingDTO:
    values: dict[str, object] = {
        "source_asset_id": "BN2531044120",
        "observed_at": _OBSERVED,
        "active_power_kw": 42.0,
        "status_text": "Grid connected",
        "daily_energy_kwh": 98.7,
        "internal_temp_c": 44.8,
    }
    values.update(overrides)
    return InverterReadingDTO(**values)


def test_a_valid_reading_is_accepted() -> None:
    reading = _string()

    result = _validate([reading])

    assert result.accepted == (reading,)
    assert result.rejected == ()
    assert result.already_present == ()
    assert result.conflicts == ()
    assert result.rejection_count == 0


def test_unknown_source_asset_id_is_rejected() -> None:
    naive = datetime(2026, 9, 28, 7, 30)
    result = _validate(
        [_string(source_asset_id="missing", observed_at=naive)]
    )

    assert result.accepted == ()
    assert len(result.rejected) == 1
    assert result.rejected[0].reason == "unknown_asset"
    assert result.rejected[0].source_asset_id == "missing"
    assert result.rejection_count == 1


def test_naive_observed_at_is_bad_time() -> None:
    result = _validate([_string(observed_at=datetime(2026, 9, 28, 7, 30))])

    assert [row.reason for row in result.rejected] == ["bad_time"]
    assert result.accepted == ()


def test_observed_at_later_than_source_time_plus_five_minutes_is_bad_time() -> None:
    on_the_limit = _string(observed_at=_SOURCE_TIME + timedelta(minutes=5))
    beyond = _string(
        observed_at=_SOURCE_TIME + timedelta(minutes=5, seconds=1)
    )
    in_the_past = _string(observed_at=_SOURCE_TIME - timedelta(days=10))

    kept = _validate([on_the_limit, in_the_past])
    rejected = _validate([beyond])

    assert kept.accepted == (on_the_limit, in_the_past)
    assert kept.rejected == ()
    assert [row.reason for row in rejected.rejected] == ["bad_time"]


@pytest.mark.parametrize(
    "current_a",
    [None, math.nan, math.inf, -math.inf],
)
def test_null_or_non_finite_current_is_missing_value(current_a: float | None) -> None:
    result = _validate([_string(current_a=current_a)])

    assert [row.reason for row in result.rejected] == ["missing_value"]
    assert result.accepted == ()


def test_near_zero_negative_current_is_clamped() -> None:
    reading = _string(current_a=-0.01, quality="ok")

    result = _validate([reading])

    assert reading.current_a == -0.01
    assert reading.quality == "ok"
    assert len(result.accepted) == 1
    assert result.accepted[0].current_a == 0.0
    assert result.accepted[0].quality == "clamped"
    assert result.rejected == ()


def test_current_exactly_at_the_clamp_floor_is_kept() -> None:
    reading = _string(current_a=-0.05)

    result = _validate([reading])

    assert result.accepted == (reading,)
    assert result.accepted[0].quality == "ok"


@pytest.mark.parametrize("current_a", [-0.05 - 1e-9, 30.1, 31])
def test_current_outside_the_allowed_range_is_rejected(current_a: float) -> None:
    result = _validate([_string(current_a=current_a)])

    assert [row.reason for row in result.rejected] == ["out_of_range"]


def test_current_at_zero_and_at_the_maximum_is_kept() -> None:
    zero = _string(current_a=0.0)
    at_max = _string(
        current_a=_MAX_CURRENT_A,
        observed_at=_OBSERVED + timedelta(minutes=5),
    )

    result = _validate([zero, at_max])

    assert result.accepted == (zero, at_max)
    assert result.rejected == ()


def test_null_voltage_is_allowed_and_voltage_above_the_max_is_rejected() -> None:
    missing_voltage = _string(voltage_v=None)
    at_max = _string(
        voltage_v=_MAX_VOLTAGE_V,
        observed_at=_OBSERVED + timedelta(minutes=5),
    )
    above = _string(voltage_v=_MAX_VOLTAGE_V + 0.1)

    result = _validate([missing_voltage, at_max, above])

    assert result.accepted == (missing_voltage, at_max)
    assert [row.reason for row in result.rejected] == ["out_of_range"]
    assert result.rejection_count == 1


def test_same_identity_and_values_is_already_present() -> None:
    result = _validate([_string(), _string()])

    assert len(result.accepted) == 1
    assert len(result.already_present) == 1
    assert result.conflicts == ()
    assert result.rejection_count == 0


def test_clamped_duplicates_with_the_same_values_are_already_present() -> None:
    result = _validate(
        [_string(current_a=-0.01), _string(current_a=-0.02)]
    )

    assert len(result.accepted) == 1
    assert result.accepted[0].current_a == 0.0
    assert result.accepted[0].quality == "clamped"
    assert len(result.already_present) == 1
    assert result.already_present[0].quality == "clamped"
    assert result.rejection_count == 0


def test_same_instant_in_another_offset_is_already_present() -> None:
    colombo = timezone(timedelta(hours=5, minutes=30))
    local = _string(observed_at=datetime(2026, 9, 28, 13, 0, tzinfo=colombo))

    result = _validate([_string(), local])

    assert len(result.accepted) == 1
    assert len(result.already_present) == 1
    assert result.rejection_count == 0


def test_same_identity_different_values_is_a_conflict(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        result = _validate(
            [
                _string(current_a=8.5, voltage_v=410.0, source_record_id="rec-a"),
                _string(current_a=3.25, voltage_v=410.0, source_record_id="rec-b"),
            ]
        )

    assert len(result.accepted) == 1
    assert len(result.conflicts) == 1
    assert result.conflicts[0].source_asset_id == _ASSET
    assert result.conflicts[0].observed_at == _OBSERVED
    assert result.rejected == ()
    assert result.rejection_count == 1
    assert _ASSET in caplog.text
    assert _OBSERVED.isoformat() in caplog.text
    assert "8.5" not in caplog.text
    assert "3.25" not in caplog.text
    assert "410" not in caplog.text
    assert "rec-a" not in caplog.text
    assert "rec-b" not in caplog.text


def test_rejected_rows_are_not_classified_as_duplicates() -> None:
    result = _validate([_string(current_a=None), _string(current_a=None)])

    assert len(result.rejected) == 2
    assert result.already_present == ()
    assert result.conflicts == ()


@pytest.mark.parametrize(
    ("status_text", "status_norm"),
    [
        ("grid connected", "producing"),
        ("GRID   CONNECTED", "producing"),
        ("Grid-connected", "producing"),
        ("Grid-connected: power limited", "producing"),
        ("Grid-connected: self-derating", "producing"),
        ("standby", "standby"),
        ("Standby :  no sunlight", "standby"),
        ("shutdown", "shutdown"),
        ("SHUTDOWN", "shutdown"),
        ("fault", "fault"),
        ("Fault", "fault"),
        ("Connected", "unknown"),
        ("faulty", "unknown"),
        (None, "unknown"),
        ("   ", "unknown"),
    ],
)
def test_inverter_status_map(
    status_text: str | None, status_norm: str
) -> None:
    reading = _inverter(status_text=status_text)

    normalized = normalize_inverter_reading(reading)

    assert normalized.status_norm == status_norm
    assert normalized.status_text == status_text
    assert normalized.source_asset_id == reading.source_asset_id
    assert normalized.observed_at == reading.observed_at
    assert normalized.active_power_kw == 42.0
    assert normalized.daily_energy_kwh == 98.7
    assert normalized.internal_temp_c == 44.8
    assert normalize_status_text(status_text) == status_norm


def test_missing_status_map_uses_the_defaults() -> None:
    assert inverter_status_map(None) == default_inverter_status_map()
    assert (
        normalize_status_text("Standby :  no sunlight", None) == "standby"
    )


def test_hyphenated_grid_connected_matches_the_spaced_key() -> None:
    stored = {"grid connected": "producing"}

    assert normalize_status_text("Grid-connected", stored) == "producing"
    assert (
        normalize_status_text("Grid-connected: power limited", stored)
        == "producing"
    )
    assert (
        normalize_status_text("Grid-connected: self-derating", stored)
        == "producing"
    )


def test_stored_status_map_replaces_the_defaults() -> None:
    stored = {"offline": "fault", "Grid Connected": "producing"}

    assert dict(inverter_status_map(stored)) == stored
    assert normalize_status_text("offline", stored) == "fault"
    assert normalize_status_text("grid connected", stored) == "producing"
    assert normalize_status_text("standby", stored) == "unknown"
