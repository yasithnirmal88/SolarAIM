from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportRow, Value, load_reports
from mock_fusionsolar.model.catalog import Catalog, DeviceType, build_catalog
from mock_fusionsolar.model.series import TimeSeriesStore, build_store

_REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_INVERTER_ID = "BN2531044120"
_FIVE_MINUTES = timedelta(minutes=5)


def _inverter_row(when: datetime, power_kw: float, current_a: float) -> ReportRow:
    values: dict[str, Value] = {
        "site_name": "Vallibel Dolahena - Plant 1",
        "manage_object": "MDB 1 - Smart Logger/MDB1 - Inverter-01",
        "active_power_kw": power_kw,
        "status_text": "Grid connected",
        "daily_energy_kwh": 10.0,
        "internal_temp_c": 40.0,
        "pv1_current_a": current_a,
        "pv1_voltage_v": 220.0,
    }
    return ReportRow(observed_at=when, values=values)


def _boundary_case() -> tuple[TimeSeriesStore, datetime, datetime, datetime]:
    t0 = datetime(2026, 9, 28, 10, 0, tzinfo=_ZONE)
    t1 = datetime(2026, 9, 28, 10, 5, tzinfo=_ZONE)
    t2 = datetime(2026, 9, 28, 10, 10, tzinfo=_ZONE)
    # Newest first, and the file range lists 29 September before 28 September,
    # so a store that skips the sort or reads dates off data rows fails.
    report = LoadedReport(
        path=Path(
            "Inverter_BN2531044120_MDB1 - Inverter-01_"
            "22858218_20260928000000_20260928235959.xlsx"
        ),
        report_type=ReportType.INVERTER,
        covered_dates=[date(2026, 9, 29), date(2026, 9, 28)],
        rows=[
            _inverter_row(t2, 3.0, 3.0),
            _inverter_row(t0, 1.0, 1.0),
            _inverter_row(t1, 2.0, 2.0),
        ],
    )
    return build_store([report]), t0, t1, t2


def _times(
    store: TimeSeriesStore, device_id: str, start: datetime, end: datetime
) -> list[datetime]:
    return [point.observed_at for point in store.query(device_id, start, end)]


def test_range_boundaries_are_inclusive_start_exclusive_end() -> None:
    store, t0, t1, t2 = _boundary_case()
    string_id = f"{_INVERTER_ID}:PV1"

    assert _times(store, _INVERTER_ID, t0, t2) == [t0, t1]
    assert _times(store, string_id, t0, t2) == [t0, t1]
    assert store.query(_INVERTER_ID, t0, t0) == []
    assert store.query(_INVERTER_ID, t2, t2) == []
    assert store.query(_INVERTER_ID, t2, t0) == []
    assert _times(store, _INVERTER_ID, t2, t2 + _FIVE_MINUTES) == [t2]
    assert _times(store, _INVERTER_ID, t0 - _FIVE_MINUTES, t0) == []
    assert _times(store, string_id, t1, t2) == [t1]
    assert _times(store, _INVERTER_ID, t0, t2 + _FIVE_MINUTES) == [t0, t1, t2]

    (inverter_point,) = store.query(_INVERTER_ID, t1, t2)
    assert inverter_point.values["active_power_kw"] == 2.0
    assert "pv1_current_a" not in inverter_point.values
    assert "site_name" not in inverter_point.values

    (string_point,) = store.query(string_id, t1, t2)
    assert string_point.values == {"current_a": 2.0, "voltage_v": 220.0}
    assert store.query("missing", t0, t2) == []


def test_coverage_uses_the_file_time_range_not_data_rows() -> None:
    store, t0, _, t2 = _boundary_case()
    covered = [date(2026, 9, 28), date(2026, 9, 29)]

    assert store.coverage(_INVERTER_ID) == covered
    assert store.coverage(f"{_INVERTER_ID}:PV1") == covered
    assert store.coverage(f"{_INVERTER_ID}:PV2") == []
    assert store.coverage("missing") == []

    observed = _times(
        store,
        _INVERTER_ID,
        t0 - _FIVE_MINUTES,
        t2 + timedelta(days=2),
    )
    assert {moment.date() for moment in observed} == {date(2026, 9, 28)}


@pytest.fixture(scope="module")
def reports() -> list[LoadedReport]:
    return load_reports(_REPORTS_DIR, _TZ)


@pytest.fixture(scope="module")
def store(reports: list[LoadedReport]) -> TimeSeriesStore:
    return build_store(reports)


@pytest.fixture(scope="module")
def catalog(reports: list[LoadedReport]) -> Catalog:
    return build_catalog(reports, _TZ, unmonitored_hint_max_current_a=1.0)


def test_sample_series_match_file_coverage_and_half_open_bounds(
    reports: list[LoadedReport],
    store: TimeSeriesStore,
    catalog: Catalog,
) -> None:
    by_type = {report.report_type: report for report in reports}
    inverter_report = by_type[ReportType.INVERTER]
    start = datetime(2026, 9, 28, tzinfo=_ZONE)
    end = datetime(2026, 9, 29, tzinfo=_ZONE)

    inverter = next(d for d in catalog.devices if d.type is DeviceType.INVERTER)
    points = store.query(inverter.id, start, end)

    assert inverter.id == _INVERTER_ID
    assert len(points) == len(inverter_report.rows)
    assert len(points) < len(inverter_report.covered_dates) * (24 * 60 // 5)
    assert store.coverage(inverter.id) == inverter_report.covered_dates
    first, second = points[0].observed_at, points[1].observed_at
    assert _times(store, inverter.id, first, second) == [first]
    assert store.query(inverter.id, points[1].observed_at, points[1].observed_at) == []

    noon = datetime(2026, 9, 28, 12, 0, tzinfo=_ZONE)
    noon_end = next(point.observed_at for point in points if point.observed_at > noon)
    pv5 = next(d for d in catalog.devices if d.name == "PV5")
    (reading,) = store.query(pv5.id, noon, noon_end)
    assert reading.observed_at == noon
    assert reading.values["current_a"] == 0.0

    strings = [d for d in catalog.devices if d.type is DeviceType.STRING]
    assert len(strings) == 28
    for string in strings:
        assert store.coverage(string.id) == inverter_report.covered_dates
        assert len(store.query(string.id, start, end)) == len(points)

    emi = next(d for d in catalog.devices if d.type is DeviceType.EMI)
    assert store.coverage(emi.id) == by_type[ReportType.EMI].covered_dates
    assert len(store.query(emi.id, start, end)) == len(by_type[ReportType.EMI].rows)

    logger_report = by_type[ReportType.SMARTLOGGER]
    assert store.coverage("mdb1") == logger_report.covered_dates
    assert len(store.query("mdb1", start, end)) == len(logger_report.rows)
    assert store.coverage("mdb2") == []
    assert store.query("mdb2", start, end) == []
