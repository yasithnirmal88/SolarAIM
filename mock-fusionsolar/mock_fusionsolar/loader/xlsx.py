import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import load_workbook

from mock_fusionsolar.loader.headers import ReportType, map_headers, normalise_header

SHEET_NAME = "5 minutes"
_HEADER_ROW = 4
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_TIME_RANGE = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) - (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"
)
_PV_CURRENT_HEADER = re.compile(r"pv\d+ input current")
_PV_FIELD = re.compile(r"pv(\d+)_(current_a|voltage_v)")
_NULL_TEXT = frozenset({"N/A", "-", ""})
_TEXT_FIELDS = frozenset({"site_name", "manage_object", "status_text"})

Value = float | str | None


class ReportFormatError(ValueError):
    def __init__(self, file_name: str, reason: str) -> None:
        self.file_name = file_name
        super().__init__(f"{file_name}: {reason}")


@dataclass(frozen=True)
class ReportRow:
    observed_at: datetime
    values: dict[str, Value]


@dataclass(frozen=True)
class LoadedReport:
    path: Path
    report_type: ReportType
    covered_dates: list[date]
    rows: list[ReportRow]


def detect_report_type(headers: list[object], file_name: str) -> ReportType:
    names = {normalise_header(str(h)) for h in headers if h is not None}
    if any(_PV_CURRENT_HEADER.fullmatch(name) for name in names):
        return ReportType.INVERTER
    if "irradiance" in names:
        return ReportType.EMI
    if "today's pv energy yield" in names:
        return ReportType.SMARTLOGGER
    raise ReportFormatError(file_name, "row 4 headers match no known report type")


def _covered_dates(row: tuple[object, ...], file_name: str) -> list[date]:
    text = " ".join(str(v) for v in row if v is not None)
    match = _TIME_RANGE.search(text)
    if match is None:
        raise ReportFormatError(file_name, f"row 1 time range not found: {text!r}")
    first = datetime.strptime(match.group(1), _TIME_FORMAT).date()
    last = datetime.strptime(match.group(2), _TIME_FORMAT).date()
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _parse_value(field: str, raw: object, file_name: str) -> Value:
    if raw is None or (isinstance(raw, str) and raw.strip() in _NULL_TEXT):
        return None
    if field in _TEXT_FIELDS:
        return str(raw).strip()
    try:
        return float(Decimal(str(raw).strip()))
    except InvalidOperation as exc:
        raise ReportFormatError(file_name, f"{field}: not a number: {raw!r}") from exc


def _drop_unused_pv_inputs(rows: list[ReportRow]) -> None:
    fields = {field for row in rows for field in row.values}
    inputs = {m.group(1) for f in fields if (m := _PV_FIELD.fullmatch(f))}
    for n in inputs:
        pair = (f"pv{n}_current_a", f"pv{n}_voltage_v")
        if all(row.values.get(f) is None for row in rows for f in pair):
            for row in rows:
                for f in pair:
                    row.values.pop(f, None)


def load_report(path: Path, timezone: str) -> LoadedReport:
    workbook = load_workbook(path, read_only=False, data_only=True)
    if SHEET_NAME not in workbook.sheetnames:
        raise ReportFormatError(path.name, f"sheet {SHEET_NAME!r} not found")
    table = list(workbook[SHEET_NAME].iter_rows(values_only=True))
    if len(table) < _HEADER_ROW:
        raise ReportFormatError(path.name, "fewer than 4 rows")

    headers = list(table[_HEADER_ROW - 1])
    report_type = detect_report_type(headers, path.name)
    columns = map_headers(report_type, headers, path.name).columns
    zone = ZoneInfo(timezone)

    rows: list[ReportRow] = []
    for line in table[_HEADER_ROW:]:
        start = str(line[columns["start_time"]]).strip()
        try:
            local = datetime.strptime(start, _TIME_FORMAT)
        except ValueError as exc:
            raise ReportFormatError(path.name, f"bad Start Time {start!r}") from exc
        values = {
            field: _parse_value(field, line[index], path.name)
            for field, index in columns.items()
            if field != "start_time"
        }
        rows.append(ReportRow(observed_at=local.replace(tzinfo=zone), values=values))

    if report_type is ReportType.INVERTER:
        _drop_unused_pv_inputs(rows)
    return LoadedReport(
        path=path,
        report_type=report_type,
        covered_dates=_covered_dates(table[0], path.name),
        rows=rows,
    )


def load_reports(reports_dir: Path, timezone: str) -> list[LoadedReport]:
    paths = sorted(
        p for p in reports_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".xlsx"
    )
    return [load_report(path, timezone) for path in paths]
