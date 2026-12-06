import logging
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

logger = logging.getLogger(__name__)


class ReportType(StrEnum):
    INVERTER = "inverter"
    EMI = "emi"
    SMARTLOGGER = "smartlogger"


class MissingHeadersError(ValueError):
    def __init__(self, file_name: str, missing: Sequence[str]) -> None:
        self.file_name = file_name
        self.missing = list(missing)
        super().__init__(
            f"{file_name}: missing required columns: {', '.join(self.missing)}"
        )


@dataclass(frozen=True)
class HeaderMap:
    columns: dict[str, int]
    ignored: list[str]
    unknown: list[str]


_WHITESPACE = re.compile(r"\s+")
_LAST_PARENTHESISED = re.compile(r"\([^()]*\)$")
_PV_INPUT = re.compile(r"pv(\d+) input (current|voltage)")
_PV_FIELD_SUFFIX = {"current": "current_a", "voltage": "voltage_v"}

# Normalised header -> canonical field. Every entry is required in its report.
_COMMON_FIELDS = {
    "site name": "site_name",
    "manageobject": "manage_object",
    "start time": "start_time",
}

_REQUIRED_FIELDS: dict[ReportType, dict[str, str]] = {
    ReportType.INVERTER: {
        "active power": "active_power_kw",
        "inverter status": "status_text",
        "daily energy": "daily_energy_kwh",
        "internal temperature": "internal_temp_c",
    },
    ReportType.EMI: {
        "irradiance": "irradiance_w_m2",
        "ambient temperature": "ambient_temp_c",
        "pv temperature": "module_temp_c",
        "wind speed": "wind_speed_ms",
        "wind direction": "wind_direction_deg",
        "daily irradiation(energy)": "daily_irradiation_kwh_m2",
        "device connection status": "status_text",
    },
    ReportType.SMARTLOGGER: {
        "active power": "active_power_kw",
        "today's pv energy yield": "daily_yield_kwh",
        "total pv yield": "total_yield_kwh",
    },
}

# Known columns that are read past without a warning.
_COMMON_IGNORED = frozenset({"management domain"})

_IGNORED: dict[ReportType, frozenset[str]] = {
    ReportType.INVERTER: frozenset(
        {
            "accumulated amount of absorbed electricity",
            "annual energy",
            "bc line voltage",
            "ca line voltage",
            "conversion efficiency",
            "grid current/grid phase a current",
            "grid frequency",
            "grid voltage/grid ab line voltage",
            "inverter shutdown time",
            "inverter startup time",
            "monthly energy",
            "output reactive power",
            "phase a voltage",
            "phase b current",
            "phase b voltage",
            "phase c current",
            "phase c voltage",
            "power factor",
            "today's yield",
            "total input power",
            "total pv yield",
            "total yield",
            "voltage between pv\u2013 and the ground",
            "wifi signal strength",
        }
    ),
    ReportType.EMI: frozenset({"daily irradiation"}),
    ReportType.SMARTLOGGER: frozenset(
        {
            "[charger] energy charged today",
            "[charger] total active power",
            "[charger] total energy charged",
            "a-b line voltage of grid",
            "a-b line voltage of medium-voltage grid",
            "a-b line voltage of medium-voltage microgrid",
            "a-b line voltage of microgrid",
            "ac total charge energy",
            "ac total discharge energy",
            "accumulated sds exception time",
            "active power at grid connection point",
            "active power of ess system",
            "active power of pcc meter",
            "active power of pv system",
            "active power percentage collected by third-party dispatch system",
            "apparent power",
            "array shutdown instruction sent by third-party dispatch system",
            "available rated array capacity in ah",
            "b-c line voltage of grid",
            "b-c line voltage of medium-voltage grid",
            "b-c line voltage of medium-voltage microgrid",
            "b-c line voltage of microgrid",
            "battery charge/discharge power",
            "c-a line voltage of grid",
            "c-a line voltage of medium-voltage grid",
            "c-a line voltage of medium-voltage microgrid",
            "c-a line voltage of microgrid",
            "chargeable capacity",
            "consumption today",
            "consumption",
            "current day feed-in to grid",
            "current day supply from grid",
            "daily charge energy",
            "daily discharge energy",
            "dischargeable capacity",
            "grid connection power",
            "grid connection switch status",
            "grid frequency",
            "grid-tied point demand",
            "highest stable charge power of ess",
            "highest stable discharge power of ess",
            "microgrid frequency",
            "original demand at grid connection point",
            "phase a active power",
            "phase a reactive power",
            "phase a voltage of grid",
            "phase a voltage of medium-voltage grid",
            "phase a voltage of medium-voltage microgrid",
            "phase a voltage of microgrid",
            "phase b active power",
            "phase b reactive power",
            "phase b voltage of grid",
            "phase b voltage of medium-voltage grid",
            "phase b voltage of medium-voltage microgrid",
            "phase b voltage of microgrid",
            "phase c active power",
            "phase c reactive power",
            "phase c voltage of grid",
            "phase c voltage of medium-voltage grid",
            "phase c voltage of medium-voltage microgrid",
            "phase c voltage of microgrid",
            "power factor",
            "pv energy yield power",
            "reactive power at grid connection point",
            "reactive power q/s collected by third-party dispatch system",
            "reactive power",
            "soc",
            "soh",
            "today's power supply from grid",
            "total active electricity",
            "total charge",
            "total discharge",
            "total feed-in to grid",
            "total negative active electricity",
            "total negative reactive energy",
            "total positive active energy",
            "total positive reactive energy",
            "total power consumption",
            "total reactive electricity",
            "total supply from grid",
            "total yield",
        }
    ),
}

_IGNORED_PATTERNS: dict[ReportType, tuple[re.Pattern[str], ...]] = {
    ReportType.INVERTER: (re.compile(r"mppt \d+ dc cumulative energy"),),
    ReportType.EMI: (),
    ReportType.SMARTLOGGER: (),
}


def normalise_header(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw).lower()
    text = _WHITESPACE.sub(" ", text).strip()
    return _LAST_PARENTHESISED.sub("", text).strip()


def _pv_field(report_type: ReportType, name: str) -> str | None:
    if report_type is not ReportType.INVERTER:
        return None
    match = _PV_INPUT.fullmatch(name)
    if match is None:
        return None
    return f"pv{int(match.group(1))}_{_PV_FIELD_SUFFIX[match.group(2)]}"


def _is_ignored(report_type: ReportType, name: str) -> bool:
    if name in _COMMON_IGNORED or name in _IGNORED[report_type]:
        return True
    return any(p.fullmatch(name) for p in _IGNORED_PATTERNS[report_type])


def map_headers(
    report_type: ReportType,
    headers: Sequence[object],
    file_name: str,
) -> HeaderMap:
    required = {**_COMMON_FIELDS, **_REQUIRED_FIELDS[report_type]}
    columns: dict[str, int] = {}
    ignored: list[str] = []
    unknown: list[str] = []

    for index, raw in enumerate(headers):
        if raw is None or not str(raw).strip():
            continue
        name = normalise_header(str(raw))
        field = required.get(name) or _pv_field(report_type, name)
        if field is not None:
            columns[field] = index
        elif _is_ignored(report_type, name):
            ignored.append(str(raw))
        else:
            unknown.append(str(raw))

    if unknown:
        logger.warning(
            "%s: unknown columns ignored: %s", file_name, ", ".join(unknown)
        )
    missing = [name for name, field in required.items() if field not in columns]
    if missing:
        raise MissingHeadersError(file_name, missing)
    return HeaderMap(columns=columns, ignored=ignored, unknown=unknown)
