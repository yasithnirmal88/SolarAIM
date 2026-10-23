import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.sources.base import SourceContractError, SourceUnavailableError
from app.sources.mock import MockSourceClient
from app.sources.registry import get_source_client

_MOCK_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "mock"
_CONTRACT_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "contract"
_MOCK_CONTRACT = (
    Path(__file__).resolve().parents[3] / "mock-fusionsolar" / "contract"
)
_OBSERVED = datetime(2026, 9, 28, 7, 35, tzinfo=UTC)
_SOURCE_TIME = datetime(2026, 9, 28, 8, 30, tzinfo=UTC)


def _load(name: str) -> object:
    return json.loads((_MOCK_FIXTURES / name).read_text(encoding="utf-8"))


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
        "source_adapter": "mock",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _recorded(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/v1/plants":
        return httpx.Response(200, json=_load("plants.json"))
    if path.endswith("/devices"):
        return httpx.Response(200, json=_load("devices.json"))
    if path == "/api/v1/time":
        return httpx.Response(200, json=_load("time.json"))
    if path == "/api/v1/health":
        return httpx.Response(200, json=_load("health.json"))
    if path.endswith("/readings"):
        follow_up = request.url.params.get("from", "").startswith("2026-09-28T13:")
        name = "readings-page-2.json" if follow_up else "readings-page-1.json"
        return httpx.Response(200, json=_load(name))
    return httpx.Response(404)


def _open(
    handler: Callable[[httpx.Request], httpx.Response],
    sleeps: list[float] | None = None,
    *,
    base_url: str = "http://127.0.0.1:8001",
    timeout_seconds: float = 10,
) -> tuple[MockSourceClient, httpx.Client]:
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    adapter = MockSourceClient(
        base_url,
        timeout_seconds=timeout_seconds,
        client=client,
        sleep=sleeps.append if sleeps is not None else lambda _delay: None,
    )
    return adapter, client


def test_contract_fixtures_match_the_mock_copy() -> None:
    mock_names = sorted(path.name for path in _MOCK_CONTRACT.glob("*.json"))
    fixture_names = sorted(path.name for path in _CONTRACT_FIXTURES.glob("*.json"))

    assert mock_names
    assert fixture_names == mock_names
    for name in mock_names:
        assert (_CONTRACT_FIXTURES / name).read_bytes() == (
            _MOCK_CONTRACT / name
        ).read_bytes()


def test_registry_returns_the_mock_adapter() -> None:
    client = get_source_client(_settings(source_timeout_seconds=4))

    try:
        assert isinstance(client, MockSourceClient)
        assert client.source_key == "mock"
        assert client.timeout_seconds == 4
        assert (
            get_source_client(_settings(source_timeout_seconds=4)) is not client
        )
    finally:
        client.close()


def test_devices_map_to_plant_inverter_and_string_assets() -> None:
    adapter, client = _open(_recorded)
    try:
        assets = adapter.fetch_assets()
    finally:
        client.close()

    assert [(asset.kind, asset.source_asset_id) for asset in assets] == [
        ("plant", "vallibel-dolahena-plant-1"),
        ("inverter", "BN2531044120"),
        ("string", "BN2531044120:PV1"),
        ("string", "BN2531044120:PV5"),
    ]
    assert all(asset.source_key == "mock" for asset in assets)
    plant, inverter, pv1, pv5 = assets
    assert plant.parent_source_asset_id is None
    assert plant.code == "vallibel-dolahena-plant-1"
    assert plant.extra == {"timezone": "Asia/Colombo"}
    assert inverter.parent_source_asset_id == "vallibel-dolahena-plant-1"
    assert inverter.code == "mdb1-inverter-01"
    assert inverter.extra == {"logger_code": "mdb1"}
    assert pv1.monitored_hint is True
    assert pv1.parent_source_asset_id == "BN2531044120"
    assert pv1.code == "mdb1-inverter-01-pv01"
    assert pv5.monitored_hint is False


@pytest.mark.parametrize(
    "base_url",
    [
        "http://127.0.0.1:8001",
        "http://127.0.0.1:8001/",
        "http://127.0.0.1:8001/api/v1",
    ],
)
def test_recorded_responses_map_to_utc_dtos(base_url: str) -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return _recorded(request)

    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    adapter, client = _open(handler, base_url=base_url)
    try:
        batch = adapter.fetch_readings(start, end)
    finally:
        client.close()

    assert batch.source_key == "mock"
    assert (batch.window_start, batch.window_end) == (start, end)
    assert batch.source_time == _SOURCE_TIME
    assert [row.model_dump() for row in batch.strings] == [
        {
            "source_asset_id": "BN2531044120:PV1",
            "observed_at": _OBSERVED,
            "current_a": 8.52,
            "voltage_v": 615.1,
            "source_record_id": None,
            "quality": "ok",
        },
        {
            "source_asset_id": "BN2531044120:PV5",
            "observed_at": _OBSERVED,
            "current_a": None,
            "voltage_v": None,
            "source_record_id": None,
            "quality": "ok",
        },
    ]
    assert [row.model_dump() for row in batch.inverters] == [
        {
            "source_asset_id": "BN2531044120",
            "observed_at": _OBSERVED,
            "active_power_kw": 42.0,
            "status_text": "Grid connected",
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
            "active_power_kw": 83.9,
            "daily_yield_kwh": 197.3,
            "total_yield_kwh": 51234.6,
        }
    ]
    assert requested[0] == "http://127.0.0.1:8001/api/v1/plants"
    next_path = _load("readings-page-1.json")["next"]
    assert f"http://127.0.0.1:8001{next_path}" in requested
    assert all("/api/v1/api/v1/" not in url for url in requested)


def test_schema_violation_is_not_retried() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/readings"):
            return httpx.Response(200, json=_load("readings-invalid.json"))
        return _recorded(request)

    adapter, client = _open(handler, sleeps)
    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 40, tzinfo=UTC)
    try:
        with pytest.raises(SourceContractError, match="readings"):
            adapter.fetch_readings(start, end)
    finally:
        client.close()

    assert calls.count("/api/v1/plants/vallibel-dolahena-plant-1/readings") == 1
    assert sleeps == []


def test_http_4xx_is_a_contract_error_and_is_not_retried() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(404)

    adapter, client = _open(handler, sleeps)
    try:
        with pytest.raises(SourceContractError, match="404"):
            adapter.health()
    finally:
        client.close()

    assert calls == ["/api/v1/health"]
    assert sleeps == []


def test_unavailable_retries_three_times() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(503)

    adapter, client = _open(handler, sleeps)
    try:
        with pytest.raises(SourceUnavailableError):
            adapter.health()
    finally:
        client.close()

    assert calls == ["/api/v1/health", "/api/v1/health", "/api/v1/health"]
    assert sleeps == [0.5, 1.0, 2.0]


def test_connection_errors_are_retried() -> None:
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    adapter, client = _open(handler, sleeps)
    try:
        with pytest.raises(SourceUnavailableError):
            adapter.health()
    finally:
        client.close()

    assert sleeps == [0.5, 1.0, 2.0]


def test_retry_stops_when_the_source_recovers() -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path == "/api/v1/health":
            attempts += 1
            if attempts < 3:
                return httpx.Response(503)
        return _recorded(request)

    adapter, client = _open(handler, sleeps)
    try:
        health = adapter.health()
    finally:
        client.close()

    assert health.ok is True
    assert health.source_time == _SOURCE_TIME
    assert attempts == 3
    assert sleeps == [0.5, 1.0]


def test_history_yields_day_sized_batches() -> None:
    start = datetime(2026, 9, 28, tzinfo=UTC)
    end = datetime(2026, 9, 30, tzinfo=UTC)
    adapter, client = _open(_recorded)
    try:
        batches = list(adapter.fetch_history(start, end))
    finally:
        client.close()

    assert [(batch.window_start, batch.window_end) for batch in batches] == [
        (start, datetime(2026, 9, 29, tzinfo=UTC)),
        (datetime(2026, 9, 29, tzinfo=UTC), end),
    ]
    assert [len(batch.strings) for batch in batches] == [2, 2]
    assert [len(batch.plant) for batch in batches] == [1, 1]


def test_naive_window_is_a_contract_error() -> None:
    adapter, client = _open(_recorded)
    try:
        with pytest.raises(SourceContractError, match="timezone-aware"):
            adapter.fetch_readings(
                datetime(2026, 9, 28, 7, 30),
                datetime(2026, 9, 28, 7, 40, tzinfo=UTC),
            )
    finally:
        client.close()
