from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportRow, load_reports
from mock_fusionsolar.model.series import TimeSeriesStore, build_store
from mock_fusionsolar.replay.query import query_replayed, source_day

_REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_INVERTER_ID = "BN2531044120"
_REAL_DAY = date(2026, 9, 28)


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=_ZONE)


@pytest.fixture(scope="module")
def store() -> TimeSeriesStore:
    return build_store(load_reports(_REPORTS_DIR, _TZ))


def test_28_day_backfill_against_one_real_day_returns_28_shifted_days(
    store: TimeSeriesStore,
) -> None:
    assert store.coverage(_INVERTER_ID) == [_REAL_DAY]
    start = _midnight(_REAL_DAY - timedelta(days=28))
    end = _midnight(_REAL_DAY)
    real = store.query(_INVERTER_ID, end, end + timedelta(days=1))

    rows = query_replayed(store, _INVERTER_ID, start, end, plant_timezone=_TZ)

    per_day = Counter(row.observed_at.date() for row in rows)
    assert sorted(per_day) == [
        _REAL_DAY - timedelta(days=n) for n in range(28, 0, -1)
    ]
    assert set(per_day.values()) == {len(real)}
    assert all(row.replayed for row in rows)
    offset = timedelta(hours=5, minutes=30)
    assert all(row.observed_at.utcoffset() == offset for row in rows)
    first_day = rows[: len(real)]
    assert [row.observed_at for row in first_day] == [
        point.observed_at - timedelta(days=28) for point in real
    ]
    assert [row.values for row in first_day] == [point.values for point in real]


def test_forward_days_loop_and_real_day_is_not_replayed(
    store: TimeSeriesStore,
) -> None:
    pv5 = f"{_INVERTER_ID}:PV5"
    start = _midnight(_REAL_DAY)
    rows = query_replayed(
        store, pv5, start, start + timedelta(days=3), plant_timezone=_TZ
    )

    by_day: dict[date, list[bool]] = {}
    for row in rows:
        by_day.setdefault(row.observed_at.date(), []).append(row.replayed)
    assert sorted(by_day) == [_REAL_DAY + timedelta(days=n) for n in range(3)]
    assert set(by_day[_REAL_DAY]) == {False}
    assert set(by_day[_REAL_DAY + timedelta(days=1)]) == {True}
    assert set(by_day[_REAL_DAY + timedelta(days=2)]) == {True}

    noon = datetime(2026, 9, 30, 12, 0, tzinfo=_ZONE)
    (reading,) = query_replayed(
        store, pv5, noon, noon + timedelta(minutes=5), plant_timezone=_TZ
    )
    assert reading.observed_at == noon
    assert reading.values["current_a"] == 0.0
    assert reading.replayed


def test_partial_day_window_and_unknown_device(store: TimeSeriesStore) -> None:
    start = datetime(2026, 10, 5, 12, 0, tzinfo=_ZONE)
    end = datetime(2026, 10, 5, 12, 10, tzinfo=_ZONE)

    rows = query_replayed(store, _INVERTER_ID, start, end, plant_timezone=_TZ)

    assert [row.observed_at for row in rows] == [
        start,
        start + timedelta(minutes=5),
    ]
    assert query_replayed(store, "missing", start, end, plant_timezone=_TZ) == []
    assert query_replayed(store, _INVERTER_ID, end, start, plant_timezone=_TZ) == []


def _two_day_store() -> TimeSeriesStore:
    def row(day: date, power_kw: float) -> ReportRow:
        return ReportRow(
            observed_at=datetime(day.year, day.month, day.day, 10, tzinfo=_ZONE),
            values={
                "site_name": "Vallibel Dolahena - Plant 1",
                "manage_object": "MDB 1 - Smart Logger/MDB1 - Inverter-01",
                "active_power_kw": power_kw,
            },
        )

    first, second = date(2026, 9, 28), date(2026, 9, 30)
    report = LoadedReport(
        path=Path(
            "Inverter_BN2531044120_MDB1 - Inverter-01_"
            "22858218_20260928000000_20260930235959.xlsx"
        ),
        report_type=ReportType.INVERTER,
        covered_dates=[first, second],
        rows=[row(first, 1.0), row(second, 2.0)],
    )
    return build_store([report])


def test_uncovered_days_map_by_offset_modulo_covered_days() -> None:
    covered = [date(2026, 9, 28), date(2026, 9, 30)]
    assert source_day(date(2026, 9, 29), covered) == covered[1]
    assert source_day(date(2026, 10, 1), covered) == covered[1]
    assert source_day(date(2026, 10, 2), covered) == covered[0]
    assert source_day(date(2026, 9, 27), covered) == covered[1]
    assert source_day(date(2026, 9, 26), covered) == covered[0]

    store = _two_day_store()
    rows = query_replayed(
        store,
        _INVERTER_ID,
        _midnight(date(2026, 9, 26)),
        _midnight(date(2026, 10, 3)),
        plant_timezone=_TZ,
    )

    assert [
        (row.observed_at.date().day, row.values["active_power_kw"], row.replayed)
        for row in rows
    ] == [
        (26, 1.0, True),
        (27, 2.0, True),
        (28, 1.0, False),
        (29, 2.0, True),
        (30, 2.0, False),
        (1, 2.0, True),
        (2, 1.0, True),
    ]
    assert all(row.observed_at.hour == 10 for row in rows)
