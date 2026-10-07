import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportFormatError

DAYLIGHT_STATUS = "Grid connected"
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_PV_FIELD = re.compile(r"pv(\d+)_(current_a|voltage_v)")


class DeviceType(StrEnum):
    LOGGER = "logger"
    INVERTER = "inverter"
    STRING = "string"
    EMI = "emi"


@dataclass(frozen=True)
class Plant:
    id: str
    code: str
    name: str
    timezone: str


@dataclass(frozen=True)
class Device:
    id: str
    code: str
    type: DeviceType
    name: str
    parent_id: str
    plant_id: str
    monitored_hint: bool | None = None


@dataclass(frozen=True)
class Catalog:
    plants: list[Plant]
    devices: list[Device]


def slug(text: str) -> str:
    normalised = unicodedata.normalize("NFKC", text).lower()
    return _NON_ALNUM.sub("-", normalised).strip("-")


def logger_code(name: str) -> str:
    return name.split(" - ", 1)[0].replace(" ", "").lower()


def serial_from_file_name(path: Path) -> str | None:
    # <Type>_<DeviceSerial>_<DeviceName>_<DeviceId>_<start>_<end>.xlsx
    parts = path.stem.split("_")
    if len(parts) < 6 or not parts[1].strip():
        return None
    return parts[1].strip()


def _identity(report: LoadedReport) -> tuple[str, str]:
    pairs = {(r.values["site_name"], r.values["manage_object"]) for r in report.rows}
    if len(pairs) != 1:
        raise ReportFormatError(
            report.path.name, f"expected one Site Name/ManageObject, found {pairs}"
        )
    site, manage_object = pairs.pop()
    if not isinstance(site, str) or not isinstance(manage_object, str):
        raise ReportFormatError(report.path.name, "Site Name or ManageObject is empty")
    return site, manage_object


def _split_manage_object(report: LoadedReport, manage_object: str) -> tuple[str, str]:
    parts = [part.strip() for part in manage_object.split("/")]
    if len(parts) != 2 or not all(parts):
        raise ReportFormatError(
            report.path.name,
            f"ManageObject is not <logger>/<device>: {manage_object!r}",
        )
    return parts[0], parts[1]


def _add_logger(loggers: dict[str, Device], name: str, plant_id: str) -> str:
    code = logger_code(name)
    loggers.setdefault(
        code,
        Device(
            id=code,
            code=code,
            type=DeviceType.LOGGER,
            name=name,
            parent_id=plant_id,
            plant_id=plant_id,
        ),
    )
    return code


def _collect_pv_inputs(
    report: LoadedReport,
    inverter_code: str,
    inputs: dict[str, set[int]],
    peaks: dict[tuple[str, int], float],
) -> None:
    for row in report.rows:
        is_daylight = row.values.get("status_text") == DAYLIGHT_STATUS
        for field, value in row.values.items():
            match = _PV_FIELD.fullmatch(field)
            if match is None:
                continue
            n = int(match.group(1))
            inputs[inverter_code].add(n)
            if is_daylight and match.group(2) == "current_a" and value is not None:
                key = (inverter_code, n)
                peaks[key] = max(peaks.get(key, float(value)), float(value))


def build_catalog(
    reports: Sequence[LoadedReport],
    timezone: str,
    unmonitored_hint_max_current_a: float,
) -> Catalog:
    plants: dict[str, Plant] = {}
    loggers: dict[str, Device] = {}
    devices: dict[ReportType, dict[str, Device]] = {
        ReportType.INVERTER: {},
        ReportType.EMI: {},
    }
    pv_inputs: dict[str, set[int]] = defaultdict(set)
    peaks: dict[tuple[str, int], float] = {}

    for report in reports:
        if not report.rows:
            continue
        site, manage_object = _identity(report)
        plant_id = slug(site)
        plants.setdefault(
            plant_id, Plant(id=plant_id, code=plant_id, name=site, timezone=timezone)
        )
        if report.report_type is ReportType.SMARTLOGGER:
            _add_logger(loggers, manage_object, plant_id)
            continue

        logger_name, device_name = _split_manage_object(report, manage_object)
        parent_id = _add_logger(loggers, logger_name, plant_id)
        code = slug(device_name)
        device = devices[report.report_type].setdefault(
            code,
            Device(
                id=serial_from_file_name(report.path) or code,
                code=code,
                type=DeviceType(report.report_type.value),
                name=device_name,
                parent_id=parent_id,
                plant_id=plant_id,
            ),
        )
        if report.report_type is ReportType.INVERTER:
            _collect_pv_inputs(report, device.code, pv_inputs, peaks)

    inverters = devices[ReportType.INVERTER]
    emis = devices[ReportType.EMI]
    ordered = [loggers[code] for code in sorted(loggers)]
    for code in sorted(inverters):
        inverter = inverters[code]
        ordered.append(inverter)
        for n in sorted(pv_inputs[code]):
            peak = peaks.get((code, n))
            is_hinted_monitored = peak is None or peak >= unmonitored_hint_max_current_a
            ordered.append(
                Device(
                    id=f"{inverter.id}:PV{n}",
                    code=f"{code}-pv{n:02d}",
                    type=DeviceType.STRING,
                    name=f"PV{n}",
                    parent_id=inverter.id,
                    plant_id=inverter.plant_id,
                    monitored_hint=is_hinted_monitored,
                )
            )
    ordered.extend(emis[code] for code in sorted(emis))
    return Catalog(plants=[plants[code] for code in sorted(plants)], devices=ordered)
