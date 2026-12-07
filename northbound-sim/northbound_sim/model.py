"""Plant, device list and 5-minute series built from FusionSolar xlsx reports.

Identity comes from the export file name
``<Type>_<SN>_<Device name>_<Device ID>_<start>_<end>.xlsx`` and from the
``Site Name`` / ``ManageObject`` columns. The numeric Device ID in the file name
is the FusionSolar device id, so it is served as the Northbound ``id``/``devId``
and the SN as ``esnCode``. Two files of one device (date-split exports) merge.
"""

import zlib
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from northbound_sim.loader.headers import ReportType
from northbound_sim.loader.xlsx import LoadedReport, ReportFormatError, Value
from northbound_sim.states import state_code

STRING_INVERTER = 1
SMART_LOGGER = 2
EMI = 10
MAX_PV_STRING_INVERTER = 36

_DEV_TYPE = {
    ReportType.INVERTER: STRING_INVERTER,
    ReportType.SMARTLOGGER: SMART_LOGGER,
    ReportType.EMI: EMI,
}

# Documented string-inverter keys the reports do not carry. Served as null so
# the client sees a realistically wide dataItemMap and must ignore extra keys.
_INVERTER_NULL_KEYS = (
    "ab_u", "bc_u", "ca_u", "a_u", "b_u", "c_u", "a_i", "b_i", "c_i",
    "efficiency", "power_factor", "elec_freq", "reactive_power",
    "mppt_power", "total_cap", "open_time", "close_time", "mppt_total_cap",
)
_EMI_NULL_KEYS = ("radiant_total", "horiz_radiant_line", "horiz_radiant_total")


def ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


@dataclass(frozen=True)
class FileIdentity:
    serial: str
    name: str
    device_id: int


def parse_file_name(path: Path) -> FileIdentity | None:
    parts = path.stem.split("_")
    if len(parts) < 6:
        return None
    serial = parts[1].strip()
    name = "_".join(parts[2:-3]).strip()
    raw_id = parts[-3].strip()
    if not serial or not raw_id.isdigit():
        return None
    return FileIdentity(serial=serial, name=name, device_id=int(raw_id))


def synthetic_id(text: str) -> int:
    # Stable positive id for a file whose name carries no Device ID.
    return 90_000_000 + zlib.crc32(text.encode("utf-8")) % 9_000_000


@dataclass
class Series:
    """5-minute rows of one device, as epoch ms plus a fixed-order value tuple."""

    keys: tuple[str, ...]
    times: list[int] = field(default_factory=list)
    rows: list[tuple[Value, ...]] = field(default_factory=list)

    def add(self, at_ms: int, values: dict[str, Value]) -> None:
        self.times.append(at_ms)
        self.rows.append(tuple(values.get(key) for key in self.keys))

    def freeze(self) -> None:
        merged: dict[int, tuple[Value, ...]] = {}
        for at_ms, row in zip(self.times, self.rows, strict=True):
            merged[at_ms] = row  # a later file wins on a duplicate timestamp
        ordered = sorted(merged)
        self.times = ordered
        self.rows = [merged[at_ms] for at_ms in ordered]

    def between(self, start_ms: int, end_ms: int) -> list[tuple[int, dict[str, Value]]]:
        """Rows with start_ms <= collectTime <= end_ms (both ends inclusive)."""
        left = bisect_right(self.times, start_ms - 1)
        right = bisect_right(self.times, end_ms)
        return [
            (self.times[i], dict(zip(self.keys, self.rows[i], strict=True)))
            for i in range(left, right)
        ]

    def latest(self, at_or_before_ms: int) -> tuple[int, dict[str, Value]] | None:
        index = bisect_right(self.times, at_or_before_ms) - 1
        if index < 0:
            return None
        return self.times[index], dict(zip(self.keys, self.rows[index], strict=True))

    @property
    def first_ms(self) -> int | None:
        return self.times[0] if self.times else None

    @property
    def last_ms(self) -> int | None:
        return self.times[-1] if self.times else None


@dataclass
class Device:
    id: int
    dev_type_id: int
    name: str
    esn_code: str
    station_code: str
    series: Series
    covered_dates: set[date] = field(default_factory=set)
    pv_inputs: set[int] = field(default_factory=set)

    def as_device_row(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "devDn": f"NE={self.id}",
            "devName": self.name,
            "stationCode": self.station_code,
            "esnCode": self.esn_code,
            "devTypeId": self.dev_type_id,
            "softwareVersion": None,
            "optimizerNumber": None,
            "invType": None,
            "model": None,
            "longitude": None,
            "latitude": None,
        }


@dataclass
class PlantModel:
    code: str
    name: str
    devices: list[Device]
    capacity_kwp: float | None
    address: str | None
    grid_connection_date: str | None

    def device(self, dev_id: int) -> Device | None:
        for device in self.devices:
            if device.id == dev_id:
                return device
        return None

    def logger(self) -> Device | None:
        for device in self.devices:
            if device.dev_type_id == SMART_LOGGER:
                return device
        return None

    def as_plant_row(self) -> dict[str, Any]:
        return {
            "plantCode": self.code,
            "plantName": self.name,
            "plantAddress": self.address,
            "longitude": None,
            "latitude": None,
            "capacity": self.capacity_kwp,
            "contactPerson": "",
            "contactMethod": "",
            "gridConnectionDate": self.grid_connection_date,
        }


@dataclass
class SimModel:
    plants: list[PlantModel]
    unknown_states: dict[str, int]
    files: int

    @property
    def devices(self) -> list[Device]:
        return [device for plant in self.plants for device in plant.devices]

    def device(self, dev_id: int) -> Device | None:
        for plant in self.plants:
            found = plant.device(dev_id)
            if found is not None:
                return found
        return None

    def device_by_sn(self, sn: str) -> Device | None:
        for device in self.devices:
            if device.esn_code == sn:
                return device
        return None

    def plant(self, code: str) -> PlantModel | None:
        for plant in self.plants:
            if plant.code == code:
                return plant
        return None

    def first_ms(self) -> int | None:
        values = [d.series.first_ms for d in self.devices if d.series.first_ms is not None]
        return min(values) if values else None

    def last_ms(self) -> int | None:
        values = [d.series.last_ms for d in self.devices if d.series.last_ms is not None]
        return max(values) if values else None

    def covered_dates(self) -> list[date]:
        return sorted({day for device in self.devices for day in device.covered_dates})


def _identity(report: LoadedReport) -> tuple[str, str]:
    pairs = {(r.values.get("site_name"), r.values.get("manage_object")) for r in report.rows}
    if len(pairs) != 1:
        raise ReportFormatError(report.path.name, f"expected one Site Name/ManageObject, found {pairs}")
    site, manage_object = pairs.pop()
    if not isinstance(site, str) or not isinstance(manage_object, str):
        raise ReportFormatError(report.path.name, "Site Name or ManageObject is empty")
    return site, manage_object


def _device_name(report: LoadedReport, manage_object: str) -> str:
    if report.report_type is ReportType.SMARTLOGGER:
        return manage_object.strip()
    parts = [part.strip() for part in manage_object.split("/")]
    if len(parts) != 2 or not all(parts):
        raise ReportFormatError(report.path.name, f"ManageObject is not <logger>/<device>: {manage_object!r}")
    return parts[1]


def _series_keys(dev_type_id: int) -> tuple[str, ...]:
    if dev_type_id == STRING_INVERTER:
        pv = tuple(
            f"pv{n}_{suffix}"
            for n in range(1, MAX_PV_STRING_INVERTER + 1)
            for suffix in ("u", "i")
        )
        return ("active_power", "inverter_state", "day_cap", "temperature", *pv)
    if dev_type_id == EMI:
        return ("radiant_line", "temperature", "pv_temperature", "wind_speed", "wind_direction")
    return ("active_power", "day_power", "total_power")


def _row_values(
    dev_type_id: int, values: dict[str, Value], unknown: dict[str, int]
) -> dict[str, Value]:
    if dev_type_id == STRING_INVERTER:
        status = values.get("status_text")
        code = state_code(status)
        if code is None and isinstance(status, str) and status.strip():
            unknown[status] = unknown.get(status, 0) + 1
        out: dict[str, Value] = {
            "active_power": values.get("active_power_kw"),
            "inverter_state": None if code is None else float(code),
            "day_cap": values.get("daily_energy_kwh"),
            "temperature": values.get("internal_temp_c"),
        }
        for n in range(1, MAX_PV_STRING_INVERTER + 1):
            out[f"pv{n}_u"] = values.get(f"pv{n}_voltage_v")
            out[f"pv{n}_i"] = values.get(f"pv{n}_current_a")
        return out
    if dev_type_id == EMI:
        return {
            "radiant_line": values.get("irradiance_w_m2"),
            "temperature": values.get("ambient_temp_c"),
            "pv_temperature": values.get("module_temp_c"),
            "wind_speed": values.get("wind_speed_ms"),
            "wind_direction": values.get("wind_direction_deg"),
        }
    return {
        "active_power": values.get("active_power_kw"),
        "day_power": values.get("daily_yield_kwh"),
        "total_power": values.get("total_yield_kwh"),
    }


def inverter_data_item_map(values: dict[str, Value], *, realtime: bool) -> dict[str, Value]:
    out = dict(values)
    for key in _INVERTER_NULL_KEYS:
        out.setdefault(key, None)
    if realtime:
        out["run_state"] = 1
    return out


def emi_data_item_map(values: dict[str, Value]) -> dict[str, Value]:
    out = dict(values)
    for key in _EMI_NULL_KEYS:
        out.setdefault(key, None)
    return out


def _next_code(base: str, index: int) -> str:
    if index == 0:
        return base
    prefix = base.rstrip("0123456789")
    digits = base[len(prefix):]
    if digits:
        return f"{prefix}{int(digits) + index:0{len(digits)}d}"
    return f"{base}-{index + 1}"


def build_model(
    reports: Iterable[LoadedReport],
    *,
    plant_code: str,
    capacity_kwp: float | None = None,
    address: str | None = None,
    timezone: str = "Asia/Colombo",
) -> SimModel:
    sites: dict[str, dict[int, Device]] = {}
    unknown: dict[str, int] = {}
    files = 0
    for report in reports:
        files += 1
        if not report.rows:
            continue
        site, manage_object = _identity(report)
        dev_type_id = _DEV_TYPE[report.report_type]
        name = _device_name(report, manage_object)
        ident = parse_file_name(report.path)
        dev_id = ident.device_id if ident else synthetic_id(f"{site}/{manage_object}")
        serial = ident.serial if ident else str(dev_id)
        devices = sites.setdefault(site, {})
        device = devices.get(dev_id)
        if device is None:
            device = Device(
                id=dev_id,
                dev_type_id=dev_type_id,
                name=name,
                esn_code=serial,
                station_code="",
                series=Series(_series_keys(dev_type_id)),
            )
            devices[dev_id] = device
        device.covered_dates.update(report.covered_dates)
        for row in report.rows:
            values = _row_values(dev_type_id, row.values, unknown)
            if dev_type_id == STRING_INVERTER:
                for n in range(1, MAX_PV_STRING_INVERTER + 1):
                    if values[f"pv{n}_u"] is not None or values[f"pv{n}_i"] is not None:
                        device.pv_inputs.add(n)
            device.series.add(ms(row.observed_at), values)

    plants: list[PlantModel] = []
    for index, site in enumerate(sorted(sites)):
        code = _next_code(plant_code, index)
        devices = sorted(sites[site].values(), key=lambda d: (d.dev_type_id != SMART_LOGGER, d.dev_type_id, d.name))
        for device in devices:
            device.station_code = code
            device.series.freeze()
        first = min((d.series.first_ms for d in devices if d.series.first_ms), default=None)
        grid_date = None
        if first is not None:
            grid_date = datetime.fromtimestamp(first / 1000, tz=ZoneInfo(timezone)).isoformat()
        plants.append(
            PlantModel(
                code=code,
                name=site,
                devices=devices,
                capacity_kwp=capacity_kwp if index == 0 else None,
                address=address if index == 0 else None,
                grid_connection_date=grid_date,
            )
        )
    return SimModel(plants=plants, unknown_states=unknown, files=files)


def load_model(paths: Sequence[Path], timezone: str, **kwargs: Any) -> SimModel:
    from northbound_sim.loader.xlsx import load_report

    def reports() -> Iterable[LoadedReport]:
        for path in paths:
            yield load_report(path, timezone)  # one workbook in memory at a time

    return build_model(reports(), timezone=timezone, **kwargs)


def report_paths(reports_dir: Path) -> list[Path]:
    if not reports_dir.is_dir():
        return []
    return sorted(
        p for p in reports_dir.rglob("*")
        if p.is_file() and p.suffix.lower() == ".xlsx" and not p.name.startswith("~$")
    )
