"""Faults and cloud events scale string current at read time only."""

from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportRow, Value
from mock_fusionsolar.model.series import TimeSeriesStore, build_store
from mock_fusionsolar.replay.faults import FaultKind, FaultStore
from mock_fusionsolar.replay.query import query_replayed

_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_DAY = date(2026, 9, 28)
_INVERTER_ID = "BN2531044120"
_PV1 = f"{_INVERTER_ID}:PV1"
_PV2 = f"{_INVERTER_ID}:PV2"
_PATH = Path(
    "Inverter_BN2531044120_MDB1 - Inverter-01_"
    "22858218_20260928000000_20260928235959.xlsx"
)


def _at(hour: int, minute: int, day: date = _DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=_ZONE)


def _row(
    when: datetime, pv1: float, pv2: float, pv1_voltage: float, pv2_voltage: float
) -> ReportRow:
    values: dict[str, Value] = {
        "site_name": "Vallibel Dolahena - Plant 1",
        "manage_object": "MDB 1 - Smart Logger/MDB1 - Inverter-01",
        "active_power_kw": 5.0,
        "status_text": "Grid connected",
        "daily_energy_kwh": 10.0,
        "internal_temp_c": 40.0,
        "pv1_current_a": pv1,
        "pv1_voltage_v": pv1_voltage,
        "pv2_current_a": pv2,
        "pv2_voltage_v": pv2_voltage,
    }
    return ReportRow(observed_at=when, values=values)


def _store() -> TimeSeriesStore:
    rows = [
        _row(_at(11, 55), 4.0, 4.0, 410.0, 510.0),
        _row(_at(12, 0), 8.0, 8.0, 420.0, 520.0),
        _row(_at(12, 5), 6.0, 6.0, 430.0, 530.0),
        _row(_at(12, 10), 10.0, 10.0, 440.0, 540.0),
    ]
    report = LoadedReport(
        path=_PATH,
        report_type=ReportType.INVERTER,
        covered_dates=[_DAY],
        rows=rows,
    )
    return build_store([report])


def _currents(
    store: TimeSeriesStore, faults: FaultStore, string_id: str
) -> list[float]:
    rows = query_replayed(
        store,
        string_id,
        _at(11, 55),
        _at(12, 15),
        plant_timezone=_TZ,
        faults=faults,
    )
    return [float(row.values["current_a"]) for row in rows]


def _stored(store: TimeSeriesStore, string_id: str) -> list[dict[str, Value]]:
    return [
        point.values for point in store.query(string_id, _at(11, 55), _at(12, 15))
    ]


def test_readings_inside_the_window_are_transformed_and_outside_are_not() -> None:
    store = _store()
    faults = FaultStore()
    fault = faults.add_fault(
        _PV1,
        FaultKind.MULTIPLIER,
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 10),
    )
    assert UUID(fault.id).version == 4

    stored = _stored(store, _PV1)
    stored_currents = [values["current_a"] for values in stored]
    rows = query_replayed(
        store,
        _PV1,
        _at(11, 55),
        _at(12, 15),
        plant_timezone=_TZ,
        faults=faults,
    )

    assert [row.observed_at for row in rows] == [
        _at(11, 55),
        _at(12, 0),
        _at(12, 5),
        _at(12, 10),
    ]
    assert [row.values["current_a"] for row in rows] == [4.0, 4.0, 3.0, 10.0]
    assert [row.values["voltage_v"] for row in rows] == [410.0, 420.0, 430.0, 440.0]
    assert [row.replayed for row in rows] == [False, False, False, False]
    assert _currents(store, faults, _PV2) == [4.0, 8.0, 6.0, 10.0]

    inverter = query_replayed(
        store,
        _INVERTER_ID,
        _at(12, 0),
        _at(12, 5),
        plant_timezone=_TZ,
        faults=faults,
    )
    assert [row.values["active_power_kw"] for row in inverter] == [5.0]
    assert "current_a" not in inverter[0].values
    assert all(
        left is right for left, right in zip(_stored(store, _PV1), stored, strict=True)
    )
    assert [values["current_a"] for values in stored] == stored_currents


def test_disconnect_zeroes_current_and_keeps_voltage() -> None:
    store = _store()
    faults = FaultStore()
    faults.add_fault(
        _PV1,
        "disconnect",
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 5),
    )

    rows = query_replayed(
        store,
        _PV1,
        _at(11, 55),
        _at(12, 10),
        plant_timezone=_TZ,
        faults=faults,
    )

    assert [(row.values["current_a"], row.values["voltage_v"]) for row in rows] == [
        (4.0, 410.0),
        (0.0, 420.0),
        (6.0, 430.0),
    ]


def test_overlapping_effects_multiply_and_cloud_is_per_string() -> None:
    store = _store()
    faults = FaultStore()
    faults.add_fault(
        _PV1,
        FaultKind.MULTIPLIER,
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 10),
    )
    faults.add_fault(
        _PV1,
        FaultKind.MULTIPLIER,
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 10),
    )
    cloud = faults.add_cloud(
        [_PV1, _PV2, _PV1],
        factor=0.5,
        start=_at(12, 5),
        end=_at(12, 10),
    )
    assert UUID(cloud.id).version == 4
    assert cloud.string_ids == (_PV1, _PV2)

    # 12:00 is two multipliers; 12:05 adds the cloud; 12:10 is the exclusive end.
    assert _currents(store, faults, _PV1) == [4.0, 2.0, 0.75, 10.0]
    assert _currents(store, faults, _PV2) == [4.0, 8.0, 3.0, 10.0]

    faults.add_fault(
        _PV1,
        FaultKind.DISCONNECT,
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 5),
    )
    assert _currents(store, faults, _PV1) == [4.0, 0.0, 0.75, 10.0]
    noon = query_replayed(
        store,
        _PV1,
        _at(12, 0),
        _at(12, 5),
        plant_timezone=_TZ,
        faults=faults,
    )
    assert noon[0].values["voltage_v"] == 420.0


def test_transform_uses_served_time_and_leaves_the_store_unchanged() -> None:
    store = _store()
    stored = store.query(_PV1, _at(12, 0), _at(12, 5))
    assert [point.values["current_a"] for point in stored] == [8.0]
    snapshot = stored[0].values

    next_day = _DAY + timedelta(days=1)
    faults = FaultStore()
    faults.add_fault(
        _PV1,
        FaultKind.MULTIPLIER,
        factor=0.5,
        start=_at(12, 0, next_day),
        end=_at(12, 5, next_day),
    )

    replayed = query_replayed(
        store,
        _PV1,
        _at(12, 0, next_day),
        _at(12, 5, next_day),
        plant_timezone=_TZ,
        faults=faults,
    )
    recorded = query_replayed(
        store,
        _PV1,
        _at(12, 0),
        _at(12, 5),
        plant_timezone=_TZ,
        faults=faults,
    )

    assert [
        (row.observed_at, row.values["current_a"], row.replayed) for row in replayed
    ] == [(_at(12, 0, next_day), 4.0, True)]
    assert [(row.values["current_a"], row.replayed) for row in recorded] == [
        (8.0, False)
    ]
    assert store.query(_PV1, _at(12, 0), _at(12, 5))[0].values is snapshot
    assert snapshot["current_a"] == 8.0

    fault_id = faults.add_fault(
        _PV1,
        FaultKind.MULTIPLIER,
        factor=0.5,
        start=_at(12, 0),
        end=_at(12, 5),
    ).id
    assert _currents(store, faults, _PV1)[1] == 4.0
    faults.remove_fault(fault_id)
    assert _currents(store, faults, _PV1)[1] == 8.0
    with pytest.raises(KeyError):
        faults.remove_fault(fault_id)


def test_empty_window_and_empty_cloud_are_rejected() -> None:
    faults = FaultStore()
    with pytest.raises(ValueError):
        faults.add_fault(
            _PV1,
            FaultKind.MULTIPLIER,
            factor=0.5,
            start=_at(12, 10),
            end=_at(12, 0),
        )
    with pytest.raises(ValueError):
        faults.add_cloud([], factor=0.5, start=_at(12, 0), end=_at(12, 5))
