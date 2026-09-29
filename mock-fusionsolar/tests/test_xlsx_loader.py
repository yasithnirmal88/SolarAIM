import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from openpyxl import Workbook

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import (
    LoadedReport,
    ReportFormatError,
    load_report,
    load_reports,
)

_REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
_TZ = "Asia/Colombo"
_EXPECTED_ROWS = {
    ReportType.INVERTER: 161,
    ReportType.EMI: 258,
    ReportType.SMARTLOGGER: 263,
}


@pytest.fixture(scope="module")
def reports() -> dict[ReportType, LoadedReport]:
    loaded = load_reports(_REPORTS_DIR, _TZ)
    assert len(loaded) == 3
    return {report.report_type: report for report in loaded}


def test_row_counts_match_the_sample_files(
    reports: dict[ReportType, LoadedReport],
) -> None:
    assert {t: len(r.rows) for t, r in reports.items()} == _EXPECTED_ROWS


def test_covered_dates_come_from_the_row_1_time_range(
    reports: dict[ReportType, LoadedReport],
) -> None:
    for report in reports.values():
        assert report.covered_dates == [date(2026, 9, 28)]


def test_start_time_is_local_plant_time(
    reports: dict[ReportType, LoadedReport],
) -> None:
    first = reports[ReportType.INVERTER].rows[0].observed_at
    assert first == datetime(2026, 9, 28, 0, 0, tzinfo=ZoneInfo(_TZ))
    assert first.utcoffset() == timedelta(hours=5, minutes=30)


def test_sample_inverter_pv5_is_zero_and_pv29_is_absent(
    reports: dict[ReportType, LoadedReport],
) -> None:
    rows = reports[ReportType.INVERTER].rows
    noon = datetime(2026, 9, 28, 12, 0, tzinfo=ZoneInfo(_TZ))
    (row,) = [r for r in rows if r.observed_at == noon]

    assert row.values["pv5_current_a"] == 0.0
    assert isinstance(row.values["status_text"], str)
    assert all("pv29_current_a" not in r.values for r in rows)
    assert all("pv29_voltage_v" not in r.values for r in rows)


def _save_workbook(path: Path, headers: list[str], data: list[list[object]]) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "5 minutes"
    sheet.append(["Time range:", "2026-09-28 00:00:00 - 2026-09-29 23:59:59"])
    sheet.append(["Export time:", "2026-09-30 08:00:00"])
    sheet.append(["N/A: not recorded"])
    sheet.append(headers)
    for line in data:
        sheet.append(line)
    workbook.save(path)
    return path


def test_values_are_typed_and_not_available_or_dash_become_null(
    tmp_path: Path,
) -> None:
    headers = [
        "Site Name",
        "ManageObject",
        "Start Time",
        "Active power(kW)",
        "Today's PV energy yield(kWh)",
        "Total PV yield(kWh)",
    ]
    data = [["Plant", "MDB 1 - Smart Logger", "2026-09-29 10:05:00", "N/A", "-", "12.5"]]
    path = _save_workbook(tmp_path / "logger.xlsx", headers, data)

    report = load_report(path, _TZ)

    assert report.report_type is ReportType.SMARTLOGGER
    assert report.covered_dates == [date(2026, 9, 28), date(2026, 9, 29)]
    (row,) = report.rows
    assert row.values["active_power_kw"] is None
    assert row.values["daily_yield_kwh"] is None
    assert row.values["total_yield_kwh"] == 12.5
    assert row.values["manage_object"] == "MDB 1 - Smart Logger"


def test_type_comes_from_row_4_not_the_file_name(tmp_path: Path) -> None:
    (source,) = sorted((_REPORTS_DIR / "Inverter").glob("*.xlsx"))
    misnamed = tmp_path / "EMI_misnamed.xlsx"
    shutil.copy(source, misnamed)

    assert load_report(misnamed, _TZ).report_type is ReportType.INVERTER


def test_unrecognised_headers_fail_with_the_file_name(tmp_path: Path) -> None:
    headers = ["Site Name", "ManageObject", "Start Time", "Something(V)"]
    path = _save_workbook(tmp_path / "Unknown.xlsx", headers, [])

    with pytest.raises(ReportFormatError, match="Unknown.xlsx"):
        load_report(path, _TZ)
