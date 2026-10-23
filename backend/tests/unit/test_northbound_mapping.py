import json
import socket
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.core.config import Settings
from app.sources.northbound import NorthboundClient
from app.sources.northbound.mapping import utc_from_epoch_ms

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "northbound"
_USER_NAME = "nb-user-example"
_SYSTEM_CODE = "nb-system-code-example"
_OBSERVED = datetime(2026, 9, 28, 7, 35, tzinfo=UTC)
_SOURCE_TIME = datetime(2026, 9, 28, 8, 30, tzinfo=UTC)
_COLLECT_MS = 1790580900000


def _load(name: str) -> dict[str, object]:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def _response(name: str) -> httpx.Response:
    recorded = _load(name)
    headers = recorded["headers"]
    body = recorded["body"]
    assert isinstance(headers, dict)
    assert isinstance(body, dict)
    return httpx.Response(200, headers=headers, json=body)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
        "source_adapter": "northbound",
        "northbound_base_url": "https://nbi.example.test",
        "northbound_user_name": _USER_NAME,
        "northbound_system_code": _SYSTEM_CODE,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _open(
    handler: Callable[[httpx.Request], httpx.Response],
) -> NorthboundClient:
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return NorthboundClient(_settings(), client=http, sleep=lambda _delay: None)


def _recorded(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/thirdData/login":
        return _response("login-success.json")
    if path == "/thirdData/stations":
        return _response("stations-page-1.json")
    if path == "/thirdData/getDevList":
        return _response("dev-list.json")
    if path == "/thirdData/getDevRealKpi":
        return _response("dev-real-kpi-inverter.json")
    if path == "/thirdData/getStationRealKpi":
        return _response("station-real-kpi.json")
    if path == "/thirdData/getDevHistoryKpi":
        body = json.loads(request.content.decode("utf-8"))
        if body.get("devTypeId") == 10:
            return _response("dev-history-emi.json")
        return _response("dev-history-inverter.json")
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*_args: object, **_kwargs: object) -> socket.socket:
        raise AssertionError("northbound tests must not open a socket")

    monkeypatch.setattr(socket, "create_connection", _blocked)


def test_epoch_milliseconds_and_local_wall_time_match_utc() -> None:
    assert utc_from_epoch_ms(_COLLECT_MS) == _OBSERVED
    local = datetime(2026, 9, 28, 13, 5, tzinfo=ZoneInfo("Asia/Colombo"))
    assert int(local.timestamp() * 1000) == _COLLECT_MS
    assert utc_from_epoch_ms(str(_COLLECT_MS)) == _OBSERVED


def test_fixtures_map_to_comparable_dto_shapes() -> None:
    client = _open(_recorded)
    try:
        assets = client.fetch_assets()
    finally:
        client.close()

    assert [(asset.kind, asset.source_asset_id) for asset in assets] == [
        ("plant", "vallibel-dolahena-plant-1"),
        ("inverter", "2531044120"),
        ("string", "2531044120:PV1"),
        ("string", "2531044120:PV5"),
    ]
    assert all(asset.source_key == "northbound" for asset in assets)
    plant, inverter, pv1, pv5 = assets
    assert plant.parent_source_asset_id is None
    assert plant.code == "vallibel-dolahena-plant-1"
    assert plant.extra["gridConnectionDate"] == "2026-09-28T13:05:00+05:30"
    assert plant.monitored_hint is None
    assert inverter.parent_source_asset_id == "vallibel-dolahena-plant-1"
    assert inverter.code == "mdb1-inverter-01"
    assert inverter.extra["devTypeId"] == "1"
    assert pv1.monitored_hint is None
    assert pv1.parent_source_asset_id == "2531044120"
    assert pv1.code == "2531044120:PV1"
    assert pv5.code == "2531044120:PV5"


def test_fixtures_map_readings_to_utc_dtos() -> None:
    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    client = _open(_recorded)
    try:
        batch = client.fetch_readings(start, end)
    finally:
        client.close()

    assert batch.source_key == "northbound"
    assert (batch.window_start, batch.window_end) == (start, end)
    assert batch.source_time == _SOURCE_TIME
    assert [row.model_dump() for row in batch.strings] == [
        {
            "source_asset_id": "2531044120:PV1",
            "observed_at": _OBSERVED,
            "current_a": 8.52,
            "voltage_v": 615.1,
            "source_record_id": None,
            "quality": "ok",
        }
    ]
    assert [row.model_dump() for row in batch.inverters] == [
        {
            "source_asset_id": "2531044120",
            "observed_at": _OBSERVED,
            "active_power_kw": 42.0,
            "status_text": "Grid-connected",
            "daily_energy_kwh": 98.7,
            "internal_temp_c": 44.8,
        }
    ]
    assert [row.model_dump() for row in batch.environment] == [
        {
            "plant_source_asset_id": "vallibel-dolahena-plant-1",
            "observed_at": _OBSERVED,
            "irradiance_w_m2": 795.0,
            "ambient_temp_c": 30.6,
            "module_temp_c": 48.1,
            "wind_speed_ms": 2.1,
        }
    ]
    assert [row.model_dump() for row in batch.plant] == [
        {
            "source_asset_id": "vallibel-dolahena-plant-1",
            "observed_at": _OBSERVED,
            "active_power_kw": None,
            "daily_yield_kwh": 197.3,
            "total_yield_kwh": 51234.6,
        }
    ]


def test_fetch_history_leaves_plant_empty() -> None:
    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    client = _open(_recorded)
    try:
        batch = next(client.fetch_history(start, end))
    finally:
        client.close()

    assert batch.plant == []
    assert len(batch.strings) == 1
    assert len(batch.inverters) == 1
    assert len(batch.environment) == 1


def test_later_windows_reuse_the_plant_and_device_lists() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _recorded(request)

    start = datetime(2026, 9, 28, tzinfo=UTC)
    client = _open(handler)
    try:
        client.fetch_assets()
        history = list(client.fetch_history(start, start + timedelta(days=2)))
        client.fetch_readings(start, start + timedelta(minutes=10))
    finally:
        client.close()

    assert len(history) == 2
    assert calls.count("/thirdData/stations") == 1
    assert calls.count("/thirdData/getDevList") == 1


def test_health_uses_current_time_without_relogin() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _recorded(request)

    client = _open(handler)
    try:
        client.post_json("/thirdData/stations", {"pageNo": 1})
        health = client.health()
    finally:
        client.close()

    assert health.ok is True
    assert health.source_time == _SOURCE_TIME
    assert calls[0] == "/thirdData/login"
    assert calls.count("/thirdData/login") == 1
    assert calls.count("/thirdData/stations") == 2
