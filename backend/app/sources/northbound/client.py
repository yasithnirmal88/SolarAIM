"""FusionSolar Northbound client for the API-account token.

Login and reuse follow ADR-0008. Payload mapping follows ADR-0008.
Documented fail codes follow ADR-0008. Call limits are still open.
Do not log a token, password, ``Authorization`` header, or raw credential.
"""

import json
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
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
from app.sources.northbound import mapping as nb

# Section 3.2.2.1: the token is valid for 30 minutes. Section 7.1: a call
# within that window extends it. This mode has no refresh token.
_TOKEN_TTL = timedelta(minutes=30)
_TOKEN_HEADER = "XSRF-TOKEN"
_JSON = "application/json"
_ACCEPT = "application/json, */*"
# Section 6.1: not online. Login once and retry the data call.
_NOT_ONLINE = 305
# ADR-0008 retryable fail codes. HTTP 5xx is handled with the status code.
_UNAVAILABLE_FAIL_CODES = frozenset(
    {20004, 305, 407, 429, 20200, 20614, 20618, 20626, 30008}
)
# Three attempts. After each unavailable response, sleep 0.5s, then 1s, then 2s.
_BACKOFF_SECONDS = (0.5, 1.0, 2.0)
_HISTORY_CHUNK = timedelta(days=1)
_HISTORY_BATCH = 10


def _origin(base_url: str) -> str:
    parts = urlsplit(base_url.strip())
    if parts.scheme not in {"http", "https"} or parts.hostname is None:
        raise SourceContractError("northbound base URL must be an http(s) origin")
    if parts.username is not None or parts.password is not None:
        raise SourceContractError("northbound base URL must not contain credentials")
    if parts.query or parts.fragment or parts.path not in {"", "/"}:
        raise SourceContractError("northbound base URL must be an origin")
    return f"{parts.scheme}://{parts.netloc}"


def _fail_code(payload: dict[str, Any]) -> int | None:
    code = payload.get("failCode")
    if isinstance(code, bool) or not isinstance(code, int):
        return None
    return code


def _require_success(payload: dict[str, Any], label: str) -> None:
    code = _fail_code(payload)
    if payload.get("success") is True and code == 0:
        return
    if code in _UNAVAILABLE_FAIL_CODES:
        raise SourceUnavailableError(
            f"northbound {label} is unavailable ({code})"
        )
    if code is None:
        raise SourceContractError(f"northbound {label} call failed")
    raise SourceContractError(f"northbound {label} returned failCode {code}")


def _epoch_ms(value: datetime) -> int:
    if value.tzinfo is None:
        raise SourceContractError("window bounds must be timezone-aware")
    return int(value.astimezone(UTC).timestamp() * 1000)


def _in_window(observed_at: datetime, window_start: datetime, window_end: datetime) -> bool:
    return window_start <= observed_at < window_end


class NorthboundClient:
    source_key = "northbound"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        now: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        if not settings.northbound_base_url.strip():
            raise SourceContractError("northbound base URL is missing")
        self._origin = _origin(settings.northbound_base_url)
        self._user_name = settings.northbound_user_name
        self._system_code = settings.northbound_system_code
        self.timeout_seconds = settings.source_timeout_seconds
        self._now = now or (lambda: datetime.now(UTC))
        self._sleep = sleep or time.sleep
        self._session_lock = threading.Lock()
        self._client = client or httpx.Client(
            timeout=self.timeout_seconds,
            trust_env=False,
        )
        self._token: str | None = None
        self._expires_at: datetime | None = None

    def __repr__(self) -> str:
        return "NorthboundClient(source_key='northbound')"

    def close(self) -> None:
        self._client.close()

    def post_json(
        self,
        path: str,
        body: dict[str, Any],
        *,
        label: str = "data",
    ) -> dict[str, Any]:
        """POST a data API with the current ``XSRF-TOKEN``.

        Login runs only when there is no token, the token is expired, or the
        body says ``failCode`` 305. A 305 is followed by one new login and one
        retry of that attempt. ``SourceUnavailableError`` is retried three
        times. ``SourceContractError`` is not retried.
        """
        error = SourceUnavailableError("northbound source is unavailable")
        for delay in _BACKOFF_SECONDS:
            try:
                return self._post_once(path, body, label)
            except SourceUnavailableError as exc:
                error = exc
                self._sleep(delay)
        raise error

    def _post_once(
        self, path: str, body: dict[str, Any], label: str
    ) -> dict[str, Any]:
        with self._session_lock:
            self._ensure_token()
            payload = self._data(path, body)
            if _fail_code(payload) == _NOT_ONLINE:
                self._login()
                payload = self._data(path, body)
            if _fail_code(payload) != _NOT_ONLINE:
                self._expires_at = self._clock() + _TOKEN_TTL
            _require_success(payload, label)
            return payload

    def fetch_assets(self) -> list[SourceAsset]:
        assets: list[SourceAsset] = []
        for plant_row in self._plant_pages():
            plant = nb.map_plant(plant_row)
            assets.append(plant)
            devices = self._devices(plant.source_asset_id)
            inverters = [device for device in devices if nb.is_inverter_device(device)]
            real_kpi = self._real_kpi_by_type(inverters)
            for device in inverters:
                inverter = nb.map_inverter(device)
                assets.append(inverter)
                dev_id = inverter.source_asset_id
                dev_type_id = nb.inverter_dev_type_id(device)
                data_item_map = real_kpi.get(dev_id, {})
                for index in nb.string_indices_from_map(data_item_map, dev_type_id):
                    assets.append(nb.map_string(dev_id, index, dev_type_id))
        return assets

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        return self._readings_batch(
            window_start,
            window_end,
            include_plant=True,
        )

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        chunk_start = start
        while chunk_start < end:
            chunk_end = min(chunk_start + _HISTORY_CHUNK, end)
            yield self._readings_batch(
                chunk_start,
                chunk_end,
                include_plant=False,
            )
            chunk_start = chunk_end

    def health(self) -> SourceHealth:
        payload = self.post_json(
            "/thirdData/stations", {"pageNo": 1}, label="plant list"
        )
        source_time = nb.response_current_time(payload)
        return SourceHealth(ok=True, source_time=source_time)

    def _readings_batch(
        self,
        window_start: datetime,
        window_end: datetime,
        *,
        include_plant: bool,
    ) -> SourceBatch:
        strings: list[StringReadingDTO] = []
        inverters: list[InverterReadingDTO] = []
        environment: list[EnvironmentReadingDTO] = []
        plant_rows: list[PlantReadingDTO] = []
        source_time: datetime | None = None
        start_ms = _epoch_ms(window_start)
        end_ms = _epoch_ms(window_end)

        for plant_row in self._plant_pages():
            plant = nb.map_plant(plant_row)
            devices = self._devices(plant.source_asset_id)
            inverter_devices = [
                device for device in devices if nb.is_inverter_device(device)
            ]
            emi_devices = [
                device
                for device in devices
                if device.get("devTypeId") in {10, "10"}
            ]
            if len(emi_devices) > 1:
                raise SourceContractError(
                    "northbound plant has more than one EMI device"
                )

            for dev_type_id in sorted(
                {nb.inverter_dev_type_id(device) for device in inverter_devices}
            ):
                ids = [
                    str(device["id"])
                    for device in inverter_devices
                    if nb.inverter_dev_type_id(device) == dev_type_id
                ]
                for batch in _chunk(ids, _HISTORY_BATCH):
                    payload = self.post_json(
                        "/thirdData/getDevHistoryKpi",
                        {
                            "devIds": ",".join(batch),
                            "devTypeId": dev_type_id,
                            "startTime": start_ms,
                            "endTime": end_ms,
                        },
                        label="historical device data",
                    )
                    source_time = _latest_time(
                        source_time, nb.response_current_time(payload)
                    )
                    for row in nb.kpi_rows(payload):
                        dev_id = str(row.get("devId", "")).strip()
                        if not dev_id:
                            raise SourceContractError(
                                "northbound historical devId is missing"
                            )
                        observed_at = nb.utc_from_epoch_ms(row.get("collectTime"))
                        if not _in_window(observed_at, window_start, window_end):
                            continue
                        data_item_map = row.get("dataItemMap")
                        if not isinstance(data_item_map, dict):
                            raise SourceContractError(
                                "northbound historical dataItemMap is missing"
                            )
                        strings.extend(
                            nb.map_string_readings(
                                dev_id,
                                observed_at,
                                data_item_map,
                                dev_type_id,
                            )
                        )
                        inverters.append(
                            nb.map_inverter_reading(
                                dev_id, observed_at, data_item_map
                            )
                        )

            if len(emi_devices) == 1:
                emi = emi_devices[0]
                station_code = nb.emi_station_code(emi)
                emi_id = str(emi["id"])
                payload = self.post_json(
                    "/thirdData/getDevHistoryKpi",
                    {
                        "devIds": emi_id,
                        "devTypeId": nb.EMI_TYPE,
                        "startTime": start_ms,
                        "endTime": end_ms,
                    },
                    label="historical EMI data",
                )
                source_time = _latest_time(
                    source_time, nb.response_current_time(payload)
                )
                for row in nb.kpi_rows(payload):
                    observed_at = nb.utc_from_epoch_ms(row.get("collectTime"))
                    if not _in_window(observed_at, window_start, window_end):
                        continue
                    data_item_map = row.get("dataItemMap")
                    if not isinstance(data_item_map, dict):
                        raise SourceContractError(
                            "northbound EMI dataItemMap is missing"
                        )
                    environment.append(
                        nb.map_environment_reading(
                            station_code, observed_at, data_item_map
                        )
                    )

            if include_plant:
                payload = self.post_json(
                    "/thirdData/getStationRealKpi",
                    {"stationCodes": plant.source_asset_id},
                    label="real-time plant data",
                )
                observed_at = nb.response_current_time(payload)
                if observed_at is None:
                    raise SourceContractError(
                        "northbound plant data has no currentTime"
                    )
                source_time = _latest_time(source_time, observed_at)
                if _in_window(observed_at, window_start, window_end):
                    for row in nb.station_kpi_rows(payload):
                        station_code = str(row.get("stationCode", "")).strip()
                        if station_code != plant.source_asset_id:
                            continue
                        data_item_map = row.get("dataItemMap")
                        if not isinstance(data_item_map, dict):
                            raise SourceContractError(
                                "northbound plant dataItemMap is missing"
                            )
                        plant_rows.append(
                            nb.map_plant_reading(
                                station_code, observed_at, data_item_map
                            )
                        )

        if source_time is None:
            source_time = self._clock()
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

    def _plant_pages(self) -> list[dict[str, Any]]:
        page_no = 1
        rows: list[dict[str, Any]] = []
        while True:
            payload = self.post_json(
                "/thirdData/stations",
                {"pageNo": page_no},
                label="plant list",
            )
            rows.extend(nb.plant_rows(payload))
            data = payload.get("data")
            page_count = 1
            if isinstance(data, dict):
                count = data.get("pageCount")
                if isinstance(count, int) and count > 0:
                    page_count = count
            if page_no >= page_count:
                return rows
            page_no += 1

    def _devices(self, station_code: str) -> list[dict[str, Any]]:
        payload = self.post_json(
            "/thirdData/getDevList",
            {"stationCodes": station_code},
            label="device list",
        )
        return nb.device_rows(payload)

    def _real_kpi_by_type(
        self, inverters: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        by_id: dict[str, dict[str, Any]] = {}
        if not inverters:
            return by_id
        for dev_type_id in sorted(
            {nb.inverter_dev_type_id(device) for device in inverters}
        ):
            ids = [
                str(device["id"])
                for device in inverters
                if nb.inverter_dev_type_id(device) == dev_type_id
            ]
            for batch in _chunk(ids, 100):
                payload = self.post_json(
                    "/thirdData/getDevRealKpi",
                    {
                        "devIds": ",".join(batch),
                        "devTypeId": dev_type_id,
                    },
                    label="real-time device data",
                )
                for row in nb.kpi_rows(payload):
                    dev_id = str(row.get("devId", "")).strip()
                    if not dev_id:
                        raise SourceContractError(
                            "northbound real-time devId is missing"
                        )
                    data_item_map = row.get("dataItemMap")
                    if not isinstance(data_item_map, dict):
                        raise SourceContractError(
                            "northbound real-time dataItemMap is missing"
                        )
                    by_id[dev_id] = data_item_map
        return by_id

    def _ensure_token(self) -> None:
        expires_at = self._expires_at
        if (
            self._token is not None
            and expires_at is not None
            and self._clock() < expires_at
        ):
            return
        self._login()

    def _login(self) -> None:
        body = self._credentials()
        self._token = None
        self._expires_at = None
        response = self._send(
            "/thirdData/login",
            body,
            {"Content-Type": _JSON},
        )
        payload = self._object(response)
        code = _fail_code(payload)
        if payload.get("success") is not True or code != 0:
            label = "unknown" if code is None else str(code)
            raise SourceContractError(f"northbound login failed ({label})")
        token = response.headers.get(_TOKEN_HEADER, "").strip()
        if not token:
            raise SourceContractError(
                "northbound login response has no XSRF-TOKEN"
            )
        self._token = token
        self._expires_at = self._clock() + _TOKEN_TTL

    def _credentials(self) -> dict[str, str]:
        user_name = self._user_name.get_secret_value()
        system_code = self._system_code.get_secret_value()
        if not user_name.strip() or not system_code.strip():
            raise SourceContractError("northbound credentials are missing")
        return {"userName": user_name, "systemCode": system_code}

    def _data(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        token = self._token
        if token is None:
            raise SourceContractError("northbound token is missing")
        return self._object(
            self._send(
                path,
                body,
                {
                    _TOKEN_HEADER: token,
                    "Content-Type": _JSON,
                    "Accept": _ACCEPT,
                },
            )
        )

    def _send(
        self, path: str, body: dict[str, Any], headers: dict[str, str]
    ) -> httpx.Response:
        try:
            return self._client.post(
                self._absolute(path),
                content=json.dumps(body).encode("utf-8"),
                headers=headers,
                timeout=self.timeout_seconds,
            )
        except httpx.TransportError as exc:
            raise SourceUnavailableError(
                "northbound source is unavailable"
            ) from exc

    def _object(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code >= 500:
            raise SourceUnavailableError(
                f"northbound source returned {response.status_code}"
            )
        if response.status_code != 200:
            raise SourceContractError(
                f"northbound source returned {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceContractError("northbound response is not JSON") from exc
        if not isinstance(payload, dict):
            raise SourceContractError("northbound response must be an object")
        return payload

    def _absolute(self, path: str) -> str:
        if not path.startswith("/thirdData/"):
            raise SourceContractError(
                "northbound path must start with /thirdData/"
            )
        return f"{self._origin}{path}"

    def _clock(self) -> datetime:
        current = self._now()
        if current.tzinfo is None:
            raise SourceContractError("northbound clock must be timezone-aware")
        return current.astimezone(UTC)


def _chunk(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _latest_time(
    current: datetime | None, candidate: datetime | None
) -> datetime | None:
    if candidate is None:
        return current
    if current is None:
        return candidate
    return max(current, candidate)
