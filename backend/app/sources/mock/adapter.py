"""HTTP adapter for the project-defined mock-fusionsolar contract.

``base_url`` is the origin (``http://127.0.0.1:8001``), without ``/api/v1``.
Request paths and a readings ``next`` cursor are resolved against that origin.
"""

import json
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

import httpx
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from app.sources.base import SourceContractError, SourceUnavailableError
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    PlantReadingDTO,
    SourceAsset,
    SourceBatch,
    SourceHealth,
    StringReadingDTO,
)

DEFAULT_CONTRACT_DIR = (
    Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "contract"
)

# Three attempts. After each unavailable response, sleep 0.5s, then 1s, then 2s.
_BACKOFF_SECONDS = (0.5, 1.0, 2.0)
_SCHEMA_NAMES = ("plants", "devices", "readings", "time", "health")
_HISTORY_CHUNK = timedelta(days=1)


def _origin(base_url: str) -> str:
    parts = urlsplit(base_url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise SourceContractError("source base URL must be an http(s) origin")
    return f"{parts.scheme}://{parts.netloc}"


def _utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise SourceContractError("timestamp is not ISO-8601") from exc
    if parsed.tzinfo is None:
        raise SourceContractError("timestamp must include an offset")
    return parsed.astimezone(UTC)


def _query_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        raise SourceContractError("window bounds must be timezone-aware")
    return value.isoformat()


def _load_validators(directory: Path) -> dict[str, Draft202012Validator]:
    validators: dict[str, Draft202012Validator] = {}
    for name in _SCHEMA_NAMES:
        path = directory / f"{name}.json"
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SourceContractError(
                f"contract schema {name} is unreadable"
            ) from exc
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise SourceContractError(
                f"contract schema {name} is invalid"
            ) from exc
        validators[name] = Draft202012Validator(
            schema,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
    return validators


def _map_plant(plant: dict[str, Any]) -> SourceAsset:
    return SourceAsset(
        kind="plant",
        source_key="mock",
        source_asset_id=plant["id"],
        parent_source_asset_id=None,
        code=plant["id"],
        name=plant["name"],
        extra={"timezone": plant["timezone"]},
    )


def _map_devices(plant_id: str, devices: list[dict[str, Any]]) -> list[SourceAsset]:
    by_id = {device["id"]: device for device in devices}
    assets: list[SourceAsset] = []
    for device in devices:
        if device["type"] in {"logger", "emi"}:
            continue
        if device["type"] == "inverter":
            parent = by_id.get(device["parent_id"])
            if parent is None or parent["type"] != "logger":
                raise SourceContractError(
                    f"inverter {device['id']} parent is not a logger"
                )
            assets.append(
                SourceAsset(
                    kind="inverter",
                    source_key="mock",
                    source_asset_id=device["id"],
                    parent_source_asset_id=plant_id,
                    code=device["code"],
                    name=device["name"],
                    extra={"logger_code": parent["code"]},
                )
            )
            continue
        assets.append(
            SourceAsset(
                kind="string",
                source_key="mock",
                source_asset_id=device["id"],
                parent_source_asset_id=device["parent_id"],
                code=device["code"],
                name=device["name"],
                monitored_hint=device["monitored_hint"],
            )
        )
    return assets


def _map_string(row: dict[str, Any]) -> StringReadingDTO:
    return StringReadingDTO(
        source_asset_id=row["id"],
        observed_at=_utc(row["observed_at"]),
        current_a=row["current_a"],
        voltage_v=row["voltage_v"],
        source_record_id=None,
        quality="ok",
    )


def _map_inverter(row: dict[str, Any]) -> InverterReadingDTO:
    return InverterReadingDTO(
        source_asset_id=row["id"],
        observed_at=_utc(row["observed_at"]),
        active_power_kw=row["active_power_kw"],
        status_text=row["status_text"],
        daily_energy_kwh=row["daily_energy_kwh"],
        internal_temp_c=row["internal_temp_c"],
    )


def _map_environment(plant_id: str, row: dict[str, Any]) -> EnvironmentReadingDTO:
    return EnvironmentReadingDTO(
        plant_source_asset_id=plant_id,
        observed_at=_utc(row["observed_at"]),
        irradiance_w_m2=row["irradiance_w_m2"],
        ambient_temp_c=row["ambient_temp_c"],
        module_temp_c=row["module_temp_c"],
        wind_speed_ms=row["wind_speed_ms"],
    )


def _map_plant_reading(plant_id: str, row: dict[str, Any]) -> PlantReadingDTO:
    return PlantReadingDTO(
        source_asset_id=plant_id,
        observed_at=_utc(row["observed_at"]),
        active_power_kw=row["active_power_kw"],
        daily_yield_kwh=row["daily_yield_kwh"],
        total_yield_kwh=row["total_yield_kwh"],
    )


class MockSourceClient:
    source_key = "mock"

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 10,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        contract_dir: Path | None = None,
    ) -> None:
        self._origin = _origin(base_url)
        self.timeout_seconds = timeout_seconds
        self._sleep = sleep
        self._client = client or httpx.Client(
            timeout=timeout_seconds,
            trust_env=False,
        )
        self._validators = _load_validators(contract_dir or DEFAULT_CONTRACT_DIR)

    def close(self) -> None:
        self._client.close()

    def fetch_assets(self) -> list[SourceAsset]:
        payload = self._get_json("/api/v1/plants", "plants")
        assets: list[SourceAsset] = []
        for plant in payload["plants"]:
            assets.append(_map_plant(plant))
            devices = self._get_json(
                f"/api/v1/plants/{quote(plant['id'], safe='')}/devices",
                "devices",
            )
            if devices["plant_id"] != plant["id"]:
                raise SourceContractError(
                    "devices response plant_id does not match the plant"
                )
            assets.extend(_map_devices(plant["id"], devices["devices"]))
        return assets

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        _query_timestamp(window_start)
        _query_timestamp(window_end)
        plants = self._get_json("/api/v1/plants", "plants")["plants"]
        strings: list[StringReadingDTO] = []
        inverters: list[InverterReadingDTO] = []
        environment: list[EnvironmentReadingDTO] = []
        plant_rows: list[PlantReadingDTO] = []
        source_time: datetime | None = None
        for plant in plants:
            for page in self._reading_pages(plant["id"], window_start, window_end):
                source_time = _utc(page["source_time"])
                strings.extend(_map_string(row) for row in page["strings"])
                inverters.extend(_map_inverter(row) for row in page["inverters"])
                environment.extend(
                    _map_environment(plant["id"], row) for row in page["environment"]
                )
                plant_rows.extend(
                    _map_plant_reading(plant["id"], row) for row in page["plant"]
                )
        if source_time is None:
            source_time = _utc(self._get_json("/api/v1/time", "time")["now"])
        return SourceBatch(
            source_key=self.source_key,
            window_start=window_start,
            window_end=window_end,
            source_time=source_time,
            strings=strings,
            inverters=inverters,
            environment=environment,
            plant=plant_rows,
        )

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        chunk_start = start
        while chunk_start < end:
            chunk_end = min(chunk_start + _HISTORY_CHUNK, end)
            yield self.fetch_readings(chunk_start, chunk_end)
            chunk_start = chunk_end

    def health(self) -> SourceHealth:
        self._get_json("/api/v1/health", "health")
        clock = self._get_json("/api/v1/time", "time")
        return SourceHealth(ok=True, source_time=_utc(clock["now"]))

    def _reading_pages(
        self, plant_id: str, window_start: datetime, window_end: datetime
    ) -> list[dict[str, Any]]:
        path = f"/api/v1/plants/{quote(plant_id, safe='')}/readings"
        params: dict[str, str] | None = {
            "from": _query_timestamp(window_start),
            "to": _query_timestamp(window_end),
        }
        pages: list[dict[str, Any]] = []
        seen: set[str] = set()
        while True:
            marker = path if params is None else f"{path}?{urlencode(params)}"
            if marker in seen:
                raise SourceContractError("readings next cursor repeated")
            seen.add(marker)
            page = self._get_json(path, "readings", params)
            pages.append(page)
            nxt = page["next"]
            if nxt is None:
                return pages
            path = nxt
            params = None

    def _get_json(
        self,
        path: str,
        schema_name: str,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        payload = self._get_with_retry(path, params)
        self._validate(schema_name, payload)
        if not isinstance(payload, dict):
            raise SourceContractError(f"{schema_name} response must be an object")
        return payload

    def _get_with_retry(
        self, path: str, params: dict[str, str] | None
    ) -> Any:
        url = self._absolute(path)
        error = SourceUnavailableError("mock source is unavailable")
        for delay in _BACKOFF_SECONDS:
            try:
                return self._once(url, params)
            except SourceUnavailableError as exc:
                error = exc
                self._sleep(delay)
        raise error

    def _once(self, url: str, params: dict[str, str] | None) -> Any:
        try:
            response = self._client.get(
                url,
                params=params,
                timeout=self.timeout_seconds,
            )
        except httpx.TransportError as exc:
            raise SourceUnavailableError("mock source is unavailable") from exc
        if response.status_code >= 500:
            raise SourceUnavailableError(
                f"mock source returned {response.status_code}"
            )
        if response.status_code != 200:
            raise SourceContractError(
                f"mock source returned {response.status_code}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise SourceContractError("mock response is not JSON") from exc

    def _absolute(self, path: str) -> str:
        if not path.startswith("/api/v1/"):
            raise SourceContractError("mock path must start with /api/v1/")
        return f"{self._origin}{path}"

    def _validate(self, schema_name: str, payload: Any) -> None:
        error = next(self._validators[schema_name].iter_errors(payload), None)
        if error is None:
            return
        location = "/".join(str(part) for part in error.absolute_path)
        where = f" at {location}" if location else ""
        raise SourceContractError(
            f"{schema_name} response failed schema{where}: {error.message}"
        )
