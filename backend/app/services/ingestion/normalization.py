"""Map inverter status text onto the normalised status set.

The map lives in ``system_configuration`` under category ``ingestion`` and key
``inverter_status_map``. When that row is missing, the defaults below are used.
Match is case-insensitive with collapsed whitespace. A hyphen is a space, so
``Grid-connected`` matches ``grid connected``. A known label may be followed
by a space or a colon, so ``Standby :  no sunlight`` is ``standby``.
Anything else is ``unknown``. Unknown texts are not rejected.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from app.sources.dto import InverterReadingDTO

INGESTION_CATEGORY = "ingestion"
INVERTER_STATUS_MAP_KEY = "inverter_status_map"

_STATUS_NORMS = frozenset(
    {"producing", "standby", "shutdown", "fault", "unknown"}
)
_WHITESPACE = re.compile(r"\s+")

DEFAULT_INVERTER_STATUS_MAP: dict[str, str] = {
    "grid connected": "producing",
    "standby": "standby",
    "shutdown": "shutdown",
    "fault": "fault",
}


def default_inverter_status_map() -> dict[str, str]:
    return dict(DEFAULT_INVERTER_STATUS_MAP)


def inverter_status_map(stored: object | None) -> Mapping[str, str]:
    if _is_status_map(stored):
        return stored
    return default_inverter_status_map()


@dataclass(frozen=True)
class NormalizedInverterReading:
    source_asset_id: str
    observed_at: datetime
    active_power_kw: float | None
    status_text: str | None
    status_norm: str
    daily_energy_kwh: float | None
    internal_temp_c: float | None


def normalize_inverter_reading(
    reading: InverterReadingDTO,
    status_map: Mapping[str, str] | None = None,
) -> NormalizedInverterReading:
    return NormalizedInverterReading(
        source_asset_id=reading.source_asset_id,
        observed_at=reading.observed_at,
        active_power_kw=reading.active_power_kw,
        status_text=reading.status_text,
        status_norm=normalize_status_text(reading.status_text, status_map),
        daily_energy_kwh=reading.daily_energy_kwh,
        internal_temp_c=reading.internal_temp_c,
    )


def normalize_status_text(
    status_text: str | None,
    status_map: Mapping[str, str] | None = None,
) -> str:
    if status_text is None:
        return "unknown"
    label = _normalize_label(status_text)
    if label == "":
        return "unknown"
    candidates = [
        (_normalize_label(key), value)
        for key, value in inverter_status_map(status_map).items()
    ]
    candidates = [(key, value) for key, value in candidates if key]
    candidates.sort(key=lambda item: len(item[0]), reverse=True)
    for key, value in candidates:
        if _matches(label, key):
            return _status_norm(value)
    return "unknown"


def _is_status_map(stored: object) -> bool:
    if not isinstance(stored, Mapping):
        return False
    return all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in stored.items()
    )


def _normalize_label(text: str) -> str:
    collapsed = text.replace("-", " ")
    return _WHITESPACE.sub(" ", collapsed).strip().casefold()


def _matches(label: str, key: str) -> bool:
    if label == key:
        return True
    if not label.startswith(key):
        return False
    return label[len(key)] in " :"


def _status_norm(value: str) -> str:
    folded = value.strip().casefold()
    if folded in _STATUS_NORMS:
        return folded
    return "unknown"
