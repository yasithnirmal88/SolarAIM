import logging
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from mock_fusionsolar.loader.headers import (
    MissingHeadersError,
    ReportType,
    map_headers,
    normalise_header,
)

_SAMPLES_DIR = (
    Path(__file__).resolve().parents[2] / "docs" / "knowledge" / "fusion_solar_reports"
)
_SAMPLE_TYPES = {
    "Inverter": ReportType.INVERTER,
    "EMI": ReportType.EMI,
    "SmartLogger": ReportType.SMARTLOGGER,
}
_EMI_HEADERS = [
    "Site Name",
    "Management Domain",
    "ManageObject",
    "Start Time",
    "Ambient temperature(℃)",
    "Daily irradiation(Energy)(kWh/㎡)",
    "Daily irradiation(MJ/㎡)",
    "Device connection status",
    "Irradiance(W/㎡)",
    "PV Temperature(℃)",
    "Wind direction(°)",
    "Wind speed(m/s)",
]


def _row4(sheet: Worksheet) -> list[object]:
    return list(next(sheet.iter_rows(min_row=4, max_row=4, values_only=True)))


def _sample_files() -> list[tuple[Path, ReportType]]:
    return [
        (path, _SAMPLE_TYPES[folder])
        for folder in _SAMPLE_TYPES
        for path in sorted((_SAMPLES_DIR / folder).glob("*.xlsx"))
    ]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Irradiance(W/㎡)", "irradiance"),
        ("Ambient temperature(℃)", "ambient temperature"),
        ("Daily irradiation(Energy)(kWh/㎡)", "daily irradiation(energy)"),
        ("Daily irradiation(MJ/㎡)", "daily irradiation"),
        ("PV15 Input Current(A)", "pv15 input current"),
        ("Total positive active energy\n(kWh)", "total positive active energy"),
        ("Apparent power(kVA )", "apparent power"),
        ("Power factor", "power factor"),
    ],
)
def test_normalise_header(raw: str, expected: str) -> None:
    assert normalise_header(raw) == expected


@pytest.mark.skipif(not _SAMPLES_DIR.is_dir(), reason="sample reports not present")
def test_all_three_sample_files_map_without_unknown_columns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    samples = _sample_files()
    assert {report_type for _, report_type in samples} == set(ReportType)

    with caplog.at_level(logging.WARNING):
        for path, report_type in samples:
            sheet = load_workbook(path, read_only=False, data_only=True)["5 minutes"]
            header_map = map_headers(report_type, _row4(sheet), path.name)
            assert header_map.unknown == []
            assert "start_time" in header_map.columns

    assert caplog.records == []


def _has_case(headers: list[str], lower: str, upper: str) -> bool:
    return any(lower in header and upper not in header for header in headers) and any(
        upper in header for header in headers
    )


@pytest.mark.skipif(not _SAMPLES_DIR.is_dir(), reason="sample reports not present")
def test_sample_inverter_maps_every_pv_input_across_the_case_change() -> None:
    paths = sorted((_SAMPLES_DIR / "Inverter").glob("*.xlsx"))
    assert paths

    for path in paths:
        sheet = load_workbook(path, read_only=False, data_only=True)["5 minutes"]
        row = _row4(sheet)
        raw = [str(cell) for cell in row if isinstance(cell, str)]
        assert _has_case(raw, "input current", "Input Current"), path.name
        assert _has_case(raw, "input voltage", "Input Voltage"), path.name

        columns = map_headers(ReportType.INVERTER, row, path.name).columns

        for n in range(1, 37):
            assert f"pv{n}_current_a" in columns, path.name
            assert f"pv{n}_voltage_v" in columns, path.name


def test_similar_names_do_not_match_by_prefix() -> None:
    emi = map_headers(ReportType.EMI, _EMI_HEADERS, "emi.xlsx")
    assert emi.columns["daily_irradiation_kwh_m2"] == _EMI_HEADERS.index(
        "Daily irradiation(Energy)(kWh/㎡)"
    )
    assert "Daily irradiation(MJ/㎡)" in emi.ignored

    logger_headers = [
        "Site Name",
        "ManageObject",
        "Start Time",
        "Active power of PV system(kW)",
        "Active power(kW)",
        "Today's PV energy yield(kWh)",
        "Total PV yield(kWh)",
    ]
    smartlogger = map_headers(ReportType.SMARTLOGGER, logger_headers, "sl.xlsx")
    assert smartlogger.columns["active_power_kw"] == 4
    assert smartlogger.ignored == ["Active power of PV system(kW)"]


def test_a_renamed_column_is_reported(caplog: pytest.LogCaptureFixture) -> None:
    workbook = Workbook()
    sheet = workbook.active
    renamed = [
        "Solar irradiance(W/㎡)" if h == "Irradiance(W/㎡)" else h
        for h in _EMI_HEADERS
    ]
    for column, header in enumerate(renamed, start=1):
        sheet.cell(row=4, column=column, value=header)

    with caplog.at_level(logging.WARNING), pytest.raises(MissingHeadersError) as exc:
        map_headers(ReportType.EMI, _row4(sheet), "EMI_renamed.xlsx")

    assert exc.value.missing == ["irradiance"]
    assert "EMI_renamed.xlsx" in str(exc.value)
    assert "irradiance" in str(exc.value)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "EMI_renamed.xlsx" in warnings[0].getMessage()
    assert "Solar irradiance(W/㎡)" in warnings[0].getMessage()


def test_unknown_extra_columns_warn_once_per_file(
    caplog: pytest.LogCaptureFixture,
) -> None:
    headers = [*_EMI_HEADERS, "New sensor A(V)", "New sensor B(V)"]

    with caplog.at_level(logging.WARNING):
        header_map = map_headers(ReportType.EMI, headers, "emi.xlsx")

    assert header_map.unknown == ["New sensor A(V)", "New sensor B(V)"]
    assert len(caplog.records) == 1
    assert "New sensor A(V), New sensor B(V)" in caplog.records[0].getMessage()
