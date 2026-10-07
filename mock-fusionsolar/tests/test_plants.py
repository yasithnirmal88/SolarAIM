import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from mock_fusionsolar.main import create_app
from mock_fusionsolar.settings import Settings

_TZ = "Asia/Colombo"
_REPORTS = Path(__file__).resolve().parents[1] / "reports"
_PLANT_ID = "vallibel-dolahena-plant-1"
_INVERTER_ID = "BN2531044120"


def _settings(reports_dir: Path) -> Settings:
    return Settings(
        reports_dir=reports_dir,
        plant_timezone=_TZ,
        default_clock_speed=0,
        replay_start=datetime(2026, 9, 28, tzinfo=ZoneInfo(_TZ)),
        _env_file=None,
    )


def _run(app: Any, scenario: Any) -> None:
    async def request() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            await scenario(client)

    asyncio.run(request())


@pytest.fixture(autouse=True)
def _clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "REPORTS_DIR",
        "PLANT_TIMEZONE",
        "DEFAULT_CLOCK_SPEED",
        "REPLAY_START",
        "UNMONITORED_HINT_MAX_CURRENT_A",
    ):
        monkeypatch.delenv(name, raising=False)


def test_plants_lists_the_sample_plant() -> None:
    app = create_app(_settings(_REPORTS))

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await client.get("/api/v1/plants")
        assert response.status_code == 200
        assert response.json() == {
            "plants": [
                {
                    "id": _PLANT_ID,
                    "name": "Vallibel Dolahena - Plant 1",
                    "timezone": _TZ,
                }
            ]
        }

    _run(app, scenario)


def test_devices_lists_loggers_inverter_strings_and_emi() -> None:
    app = create_app(_settings(_REPORTS))

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await client.get(f"/api/v1/plants/{_PLANT_ID}/devices")
        assert response.status_code == 200
        body = response.json()
        assert body["plant_id"] == _PLANT_ID
        devices = body["devices"]

        by_type: dict[str, list[dict[str, Any]]] = {}
        for device in devices:
            by_type.setdefault(device["type"], []).append(device)
        assert sorted(by_type) == ["emi", "inverter", "logger", "string"]
        assert [d["id"] for d in by_type["logger"]] == ["mdb1", "mdb2"]
        assert by_type["inverter"] == [
            {
                "id": _INVERTER_ID,
                "code": "mdb1-inverter-01",
                "type": "inverter",
                "name": "MDB1 - Inverter-01",
                "parent_id": "mdb1",
                "monitored_hint": None,
            }
        ]

        strings = by_type["string"]
        assert len(strings) == 28
        assert all(s["parent_id"] == _INVERTER_ID for s in strings)
        assert [s["name"] for s in strings if s["monitored_hint"] is False] == [
            "PV5",
            "PV14",
            "PV19",
            "PV24",
        ]
        pv7 = next(s for s in strings if s["name"] == "PV7")
        assert (pv7["id"], pv7["code"]) == (
            f"{_INVERTER_ID}:PV7",
            "mdb1-inverter-01-pv07",
        )
        assert all(
            d["monitored_hint"] is None for d in devices if d["type"] != "string"
        )

    _run(app, scenario)


def test_devices_of_an_unknown_plant_is_404() -> None:
    app = create_app(_settings(_REPORTS))

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await client.get("/api/v1/plants/unknown/devices")
        assert response.status_code == 404

    _run(app, scenario)


def test_empty_reports_dir_lists_no_plants(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await client.get("/api/v1/plants")
        assert response.status_code == 200
        assert response.json() == {"plants": []}

    _run(app, scenario)
