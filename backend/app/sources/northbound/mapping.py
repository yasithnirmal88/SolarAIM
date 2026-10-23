"""Map Northbound JSON payloads onto source DTOs (ADR-0008)."""

from datetime import UTC, datetime
from typing import Any

from app.sources.base import SourceContractError
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    PlantReadingDTO,
    SourceAsset,
    StringReadingDTO,
)

_SOURCE_KEY = "northbound"
_INVERTER_TYPES = frozenset({1, 38})
EMI_TYPE = 10
_MAX_PV = {1: 36, 38: 8}

_INVERTER_STATE_TEXT: dict[int, str] = {
    0: "Standby: initializing",
    1: "Standby: insulation resistance detecting",
    2: "Standby: irradiation detecting",
    3: "Standby: grid detecting",
    256: "Start",
    512: "Grid-connected",
    513: "Grid-connected: power limited",
    514: "Grid-connected: self-derating",
    768: "Shutdown: on fault",
    769: "Shutdown: on command",
    770: "Shutdown: OVGR",
    771: "Shutdown: communication interrupted",
    772: "Shutdown: power limited",
    773: "Shutdown: manual startup required",
    774: "Shutdown: DC switch disconnected",
    1025: "Grid scheduling: cosψ-P curve",
    1026: "Grid scheduling: Q-U curve",
    1280: "Ready for terminal test",
    1281: "Terminal testing...",
    1536: "Inspection in progress",
    1792: "AFCI self-check",
    2048: "I-V scanning",
    2304: "DC input detection",
    40960: "Standby: no irradiation",
    45056: "Communication interrupted (written by SmartLogger)",
    49152: "Loading... (written by SmartLogger)",
}


def utc_from_epoch_ms(value: object) -> datetime:
    if isinstance(value, bool) or value is None:
        raise SourceContractError("northbound timestamp is missing")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise SourceContractError("northbound timestamp is missing")
        try:
            parsed = int(text)
        except ValueError:
            raise SourceContractError("northbound timestamp is not milliseconds") from None
        value = parsed
    if not isinstance(value, int):
        raise SourceContractError("northbound timestamp is not milliseconds")
    return datetime.fromtimestamp(value / 1000, tz=UTC)


def optional_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise SourceContractError("northbound numeric field is invalid")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            raise SourceContractError("northbound numeric field is invalid") from None
    raise SourceContractError("northbound numeric field is invalid")


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _extra_value(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def plant_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, dict) and isinstance(data.get("list"), list):
        rows = data["list"]
    elif isinstance(data, list):
        rows = data
    else:
        raise SourceContractError("northbound plant list is missing")
    if not all(isinstance(row, dict) for row in rows):
        raise SourceContractError("northbound plant list is invalid")
    return rows


def device_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise SourceContractError("northbound device list is missing")
    if not all(isinstance(row, dict) for row in data):
        raise SourceContractError("northbound device list is invalid")
    return data


def kpi_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise SourceContractError("northbound device data is missing")
    if not all(isinstance(row, dict) for row in data):
        raise SourceContractError("northbound device data is invalid")
    return data


def station_kpi_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise SourceContractError("northbound plant data is missing")
    if not all(isinstance(row, dict) for row in data):
        raise SourceContractError("northbound plant data is invalid")
    return data


def response_current_time(payload: dict[str, Any]) -> datetime | None:
    params = payload.get("params")
    if not isinstance(params, dict):
        return None
    current = params.get("currentTime")
    if current is None:
        return None
    return utc_from_epoch_ms(current)


def map_plant(row: dict[str, Any]) -> SourceAsset:
    plant_code = _text(row.get("plantCode"))
    if not plant_code:
        raise SourceContractError("northbound plantCode is missing")
    plant_name = _text(row.get("plantName")) or plant_code
    extra: dict[str, str] = {}
    capacity = _extra_value(row.get("capacity"))
    if capacity is not None:
        extra["capacity"] = capacity
    grid_date = _extra_value(row.get("gridConnectionDate"))
    if grid_date is not None:
        extra["gridConnectionDate"] = grid_date
    address = _extra_value(row.get("plantAddress"))
    if address is not None:
        extra["plantAddress"] = address
    return SourceAsset(
        kind="plant",
        source_key=_SOURCE_KEY,
        source_asset_id=plant_code,
        parent_source_asset_id=None,
        code=plant_code,
        name=plant_name,
        monitored_hint=None,
        extra=extra,
    )


def map_inverter(device: dict[str, Any]) -> SourceAsset:
    device_id = device.get("id")
    if device_id is None or isinstance(device_id, bool):
        raise SourceContractError("northbound inverter id is missing")
    source_asset_id = str(device_id)
    station_code = _text(device.get("stationCode"))
    if not station_code:
        raise SourceContractError("northbound inverter stationCode is missing")
    dev_name = _text(device.get("devName")) or source_asset_id
    esn_code = _extra_value(device.get("esnCode"))
    code = esn_code or source_asset_id
    extra: dict[str, str] = {}
    for key in (
        "devDn",
        "esnCode",
        "invType",
        "model",
        "devTypeId",
        "softwareVersion",
    ):
        mapped = _extra_value(device.get(key))
        if mapped is not None:
            extra[key] = mapped
    return SourceAsset(
        kind="inverter",
        source_key=_SOURCE_KEY,
        source_asset_id=source_asset_id,
        parent_source_asset_id=station_code,
        code=code,
        name=dev_name,
        monitored_hint=None,
        extra=extra,
    )


def map_string(inverter_id: str, index: int, dev_type_id: int) -> SourceAsset:
    source_asset_id = f"{inverter_id}:PV{index}"
    return SourceAsset(
        kind="string",
        source_key=_SOURCE_KEY,
        source_asset_id=source_asset_id,
        parent_source_asset_id=inverter_id,
        code=source_asset_id,
        name=f"PV{index}",
        monitored_hint=None,
        extra={"devTypeId": str(dev_type_id)},
    )


def string_indices_from_map(
    data_item_map: dict[str, Any], dev_type_id: int
) -> list[int]:
    limit = _MAX_PV.get(dev_type_id)
    if limit is None:
        return []
    indices: list[int] = []
    for index in range(1, limit + 1):
        current = data_item_map.get(f"pv{index}_i")
        voltage = data_item_map.get(f"pv{index}_u")
        if current is None and voltage is None:
            continue
        indices.append(index)
    return indices


def inverter_status_text(value: object) -> str | None:
    number = optional_float(value)
    if number is None:
        return None
    code = int(number)
    if code in _INVERTER_STATE_TEXT:
        return _INVERTER_STATE_TEXT[code]
    if number.is_integer():
        return str(code)
    return str(number)


def map_string_readings(
    dev_id: str,
    observed_at: datetime,
    data_item_map: dict[str, Any],
    dev_type_id: int,
) -> list[StringReadingDTO]:
    rows: list[StringReadingDTO] = []
    for index in string_indices_from_map(data_item_map, dev_type_id):
        rows.append(
            StringReadingDTO(
                source_asset_id=f"{dev_id}:PV{index}",
                observed_at=observed_at,
                current_a=optional_float(data_item_map.get(f"pv{index}_i")),
                voltage_v=optional_float(data_item_map.get(f"pv{index}_u")),
                source_record_id=None,
                quality="ok",
            )
        )
    return rows


def map_inverter_reading(
    dev_id: str,
    observed_at: datetime,
    data_item_map: dict[str, Any],
) -> InverterReadingDTO:
    return InverterReadingDTO(
        source_asset_id=dev_id,
        observed_at=observed_at,
        active_power_kw=optional_float(data_item_map.get("active_power")),
        status_text=inverter_status_text(data_item_map.get("inverter_state")),
        daily_energy_kwh=optional_float(data_item_map.get("day_cap")),
        internal_temp_c=optional_float(data_item_map.get("temperature")),
    )


def map_environment_reading(
    plant_source_asset_id: str,
    observed_at: datetime,
    data_item_map: dict[str, Any],
) -> EnvironmentReadingDTO:
    return EnvironmentReadingDTO(
        plant_source_asset_id=plant_source_asset_id,
        observed_at=observed_at,
        irradiance_w_m2=optional_float(data_item_map.get("radiant_line")),
        ambient_temp_c=optional_float(data_item_map.get("temperature")),
        module_temp_c=optional_float(data_item_map.get("pv_temperature")),
        wind_speed_ms=optional_float(data_item_map.get("wind_speed")),
    )


def map_plant_reading(
    source_asset_id: str,
    observed_at: datetime,
    data_item_map: dict[str, Any],
) -> PlantReadingDTO:
    return PlantReadingDTO(
        source_asset_id=source_asset_id,
        observed_at=observed_at,
        active_power_kw=None,
        daily_yield_kwh=optional_float(data_item_map.get("day_power")),
        total_yield_kwh=optional_float(data_item_map.get("total_power")),
    )


def is_inverter_device(device: dict[str, Any]) -> bool:
    dev_type_id = device.get("devTypeId")
    if isinstance(dev_type_id, str):
        try:
            dev_type_id = int(dev_type_id.strip())
        except ValueError:
            return False
    return dev_type_id in _INVERTER_TYPES


def inverter_dev_type_id(device: dict[str, Any]) -> int:
    dev_type_id = device.get("devTypeId")
    if isinstance(dev_type_id, str):
        dev_type_id = int(dev_type_id.strip())
    if dev_type_id not in _INVERTER_TYPES:
        raise SourceContractError("northbound device is not an inverter")
    return int(dev_type_id)


def emi_station_code(device: dict[str, Any]) -> str:
    station_code = _text(device.get("stationCode"))
    if not station_code:
        raise SourceContractError("northbound EMI stationCode is missing")
    return station_code
