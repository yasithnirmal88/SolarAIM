from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from re import compile as compile_re

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportRow, Value
from mock_fusionsolar.model.catalog import (
    _identity,
    _split_manage_object,
    logger_code,
    serial_from_file_name,
    slug,
)

_PV_FIELD = compile_re(r"pv(\d+)_(current_a|voltage_v)")
_INVERTER_FIELDS = (
    "active_power_kw",
    "status_text",
    "daily_energy_kwh",
    "internal_temp_c",
)
_ENVIRONMENT_FIELDS = (
    "irradiance_w_m2",
    "ambient_temp_c",
    "module_temp_c",
    "wind_speed_ms",
    "wind_direction_deg",
    "daily_irradiation_kwh_m2",
    "status_text",
)
_PLANT_FIELDS = ("active_power_kw", "daily_yield_kwh", "total_yield_kwh")


@dataclass(frozen=True)
class Observation:
    observed_at: datetime
    values: dict[str, Value]


@dataclass
class _Bucket:
    points: list[Observation] = field(default_factory=list)
    covered_dates: set[date] = field(default_factory=set)


@dataclass(frozen=True)
class _Series:
    observed_at: tuple[datetime, ...]
    observations: tuple[Observation, ...]
    covered_dates: tuple[date, ...]


class TimeSeriesStore:
    def __init__(self, series: dict[str, _Series]) -> None:
        self._series = series

    def query(
        self, device_id: str, start: datetime, end: datetime
    ) -> list[Observation]:
        """Observations whose observed_at is in [start, end)."""
        series = self._series.get(device_id)
        if series is None:
            return []
        left = bisect_left(series.observed_at, start)
        right = bisect_left(series.observed_at, end)
        return list(series.observations[left:right])

    def coverage(self, device_id: str) -> list[date]:
        series = self._series.get(device_id)
        if series is None:
            return []
        return list(series.covered_dates)


def build_store(reports: Sequence[LoadedReport]) -> TimeSeriesStore:
    buckets: dict[str, _Bucket] = {}
    for report in reports:
        if report.rows:
            _add_report(buckets, report)
    return TimeSeriesStore(
        {device_id: _freeze(bucket) for device_id, bucket in buckets.items()}
    )


def _add_report(buckets: dict[str, _Bucket], report: LoadedReport) -> None:
    _, manage_object = _identity(report)
    if report.report_type is ReportType.SMARTLOGGER:
        _extend(buckets, logger_code(manage_object), report, _PLANT_FIELDS)
        return

    _, device_name = _split_manage_object(report, manage_object)
    device_id = serial_from_file_name(report.path) or slug(device_name)
    if report.report_type is ReportType.EMI:
        _extend(buckets, device_id, report, _ENVIRONMENT_FIELDS)
        return

    _extend(buckets, device_id, report, _INVERTER_FIELDS)
    _add_strings(buckets, device_id, report)


def _extend(
    buckets: dict[str, _Bucket],
    device_id: str,
    report: LoadedReport,
    fields: tuple[str, ...],
) -> None:
    bucket = buckets.setdefault(device_id, _Bucket())
    bucket.covered_dates.update(report.covered_dates)
    for row in report.rows:
        bucket.points.append(Observation(row.observed_at, _pick(row.values, fields)))


def _add_strings(
    buckets: dict[str, _Bucket], inverter_id: str, report: LoadedReport
) -> None:
    touched: set[str] = set()
    for row in report.rows:
        for number, values in _string_values(row).items():
            string_id = f"{inverter_id}:PV{number}"
            touched.add(string_id)
            buckets.setdefault(string_id, _Bucket()).points.append(
                Observation(row.observed_at, values)
            )
    for string_id in touched:
        buckets[string_id].covered_dates.update(report.covered_dates)


def _string_values(row: ReportRow) -> dict[int, dict[str, Value]]:
    grouped: dict[int, dict[str, Value]] = {}
    for field, value in row.values.items():
        match = _PV_FIELD.fullmatch(field)
        if match is None:
            continue
        grouped.setdefault(int(match.group(1)), {})[match.group(2)] = value
    return grouped


def _pick(values: dict[str, Value], fields: tuple[str, ...]) -> dict[str, Value]:
    return {name: values[name] for name in fields if name in values}


def _freeze(bucket: _Bucket) -> _Series:
    bucket.points.sort(key=lambda point: point.observed_at)
    return _Series(
        observed_at=tuple(point.observed_at for point in bucket.points),
        observations=tuple(bucket.points),
        covered_dates=tuple(sorted(bucket.covered_dates)),
    )
