import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from mock_fusionsolar.main import create_app
from mock_fusionsolar.settings import Settings

_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_ROOT = Path(__file__).resolve().parents[1]
_CONTRACT = _ROOT / "contract"
_REPORTS = _ROOT / "reports"
_PLANT_ID = "vallibel-dolahena-plant-1"
_DIALECT = "https://json-schema.org/draft/2020-12/schema"
_BODIES = (
    "health.json",
    "plants.json",
    "devices.json",
    "readings.json",
    "time.json",
    "fault.json",
    "cloud.json",
    "faults.json",
    "reload.json",
)
_LISTS = ("strings", "inverters", "environment", "plant")
_NOON = "2026-09-28T12:00:00+05:30"
_PV1 = "BN2531044120:PV1"


def _schema(name: str) -> dict[str, Any]:
    return json.loads((_CONTRACT / name).read_text(encoding="utf-8"))


def _validators() -> dict[str, Draft202012Validator]:
    checker = Draft202012Validator.FORMAT_CHECKER
    return {
        name: Draft202012Validator(_schema(name), format_checker=checker)
        for name in _BODIES
    }


def _accept(validator: Draft202012Validator, instance: Any) -> None:
    validator.validate(instance)


def _reject(validator: Draft202012Validator, instance: Any) -> None:
    with pytest.raises(ValidationError):
        validator.validate(instance)


def _settings() -> Settings:
    return Settings(
        reports_dir=_REPORTS,
        plant_timezone=_TZ,
        default_clock_speed=0,
        replay_start=datetime(2026, 9, 29, tzinfo=_ZONE),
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


def test_schemas_are_draft_2020_12_and_closed() -> None:
    found = sorted(path.name for path in _CONTRACT.glob("*.json"))
    assert found == sorted(_BODIES)

    shapes: dict[str, dict[str, Any]] = {}
    for name in _BODIES:
        schema = _schema(name)
        assert schema["$schema"] == _DIALECT
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        Draft202012Validator.check_schema(schema)
        shapes[name] = schema

    offset = shapes["time.json"]["$defs"]["offsetDateTime"]
    for name in ("readings.json", "fault.json", "cloud.json", "faults.json"):
        assert shapes[name]["$defs"]["offsetDateTime"] == offset
    local_date = shapes["health.json"]["$defs"]["localDate"]
    assert shapes["reload.json"]["$defs"]["localDate"] == local_date
    assert shapes["faults.json"]["$defs"]["fault"]["required"] == (
        shapes["fault.json"]["required"]
    )
    assert shapes["faults.json"]["$defs"]["fault"]["properties"] == (
        shapes["fault.json"]["properties"]
    )
    assert shapes["faults.json"]["$defs"]["cloud"]["required"] == (
        shapes["cloud.json"]["required"]
    )
    assert shapes["faults.json"]["$defs"]["cloud"]["properties"] == (
        shapes["cloud.json"]["properties"]
    )


def test_every_endpoint_response_validates() -> None:
    schemas = _validators()
    app = create_app(_settings())

    async def scenario(client: httpx.AsyncClient) -> None:
        health = await client.get("/api/v1/health")
        assert health.status_code == 200
        health_body = health.json()
        assert health_body["loaded_files"] == 3
        _accept(schemas["health.json"], health_body)

        plants = await client.get("/api/v1/plants")
        assert plants.status_code == 200
        _accept(schemas["plants.json"], plants.json())

        devices = await client.get(f"/api/v1/plants/{_PLANT_ID}/devices")
        assert devices.status_code == 200
        devices_body = devices.json()
        _accept(schemas["devices.json"], devices_body)
        hinted_logger = dict(devices_body["devices"][0])
        assert hinted_logger["type"] == "logger"
        hinted_logger["monitored_hint"] = True
        _reject(
            schemas["devices.json"],
            {"plant_id": _PLANT_ID, "devices": [hinted_logger]},
        )
        unhinted_string = next(
            dict(d) for d in devices_body["devices"] if d["type"] == "string"
        )
        unhinted_string["monitored_hint"] = None
        _reject(
            schemas["devices.json"],
            {"plant_id": _PLANT_ID, "devices": [unhinted_string]},
        )

        time_body = (await client.get("/api/v1/time")).json()
        _accept(schemas["time.json"], time_body)
        without_end = dict(time_body)
        without_end["replay_end"] = None
        _accept(schemas["time.json"], without_end)
        bad_speed = dict(time_body)
        bad_speed["speed"] = 7
        _reject(schemas["time.json"], bad_speed)

        pages = await _reading_pages(
            client,
            schemas["readings.json"],
            {
                "from": "2026-09-28T00:00:00+05:30",
                "to": "2026-09-29T00:00:00+05:30",
            },
        )
        assert len(pages) >= 2
        assert isinstance(pages[0]["next"], str)
        assert pages[-1]["next"] is None
        assert all(any(page[name] for page in pages) for name in _LISTS)
        rows = [row for page in pages for name in _LISTS for row in page[name]]
        assert all(row["replayed"] is False for row in rows)
        (pv5,) = [
            row
            for page in pages
            for row in page["strings"]
            if row["id"] == "BN2531044120:PV5" and row["observed_at"] == _NOON
        ]
        assert pv5["current_a"] == 0.0

        drifted = dict(pages[0])
        drifted["extra"] = True
        _reject(schemas["readings.json"], drifted)
        string_row = dict(pages[0]["strings"][0])
        string_row["current_a"] = None
        nullable = dict(pages[0])
        nullable["strings"] = [string_row]
        _accept(schemas["readings.json"], nullable)
        string_row["extra"] = 1
        _reject(schemas["readings.json"], nullable)
        naive = dict(pages[0]["strings"][0])
        naive["observed_at"] = "2026-09-28T12:00:00"
        undated = dict(pages[0])
        undated["strings"] = [naive]
        _reject(schemas["readings.json"], undated)

        changed = await client.post("/api/v1/control/clock", json={"speed": 12})
        assert changed.status_code == 200
        _accept(schemas["time.json"], changed.json())

        empty = (await client.get("/api/v1/control/faults")).json()
        assert empty == {"faults": [], "clouds": []}
        _accept(schemas["faults.json"], empty)

        created = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "multiplier",
                "factor": 0.5,
                "from": _NOON,
                "until": "2026-09-28T12:05:00+05:30",
            },
        )
        assert created.status_code == 201
        _accept(schemas["fault.json"], created.json())

        cloud = await client.post(
            "/api/v1/control/cloud",
            json={
                "string_ids": [_PV1, "BN2531044120:PV2"],
                "factor": 0.5,
                "from": _NOON,
                "until": "2026-09-28T12:05:00+05:30",
            },
        )
        assert cloud.status_code == 201
        _accept(schemas["cloud.json"], cloud.json())

        listed = (await client.get("/api/v1/control/faults")).json()
        _accept(schemas["faults.json"], listed)
        assert listed["faults"] == [created.json()]
        assert listed["clouds"] == [cloud.json()]

        reloaded = await client.post("/api/v1/control/reload")
        assert reloaded.status_code == 200
        assert reloaded.json()["date_coverage"] == ["2026-09-28"]
        _accept(schemas["reload.json"], reloaded.json())

        jumped = await client.post(
            "/api/v1/control/clock",
            json={"jump_to": "2026-09-30T00:00:00+05:30"},
        )
        _accept(schemas["time.json"], jumped.json())
        replayed_pages = await _reading_pages(
            client,
            schemas["readings.json"],
            {
                "from": "2026-09-29T12:00:00+05:30",
                "to": "2026-09-29T12:05:00+05:30",
            },
        )
        assert len(replayed_pages) == 1
        assert replayed_pages[0]["next"] is None
        replayed_rows = [
            row for name in _LISTS for row in replayed_pages[0][name]
        ]
        assert replayed_rows
        assert all(row["replayed"] is True for row in replayed_rows)

        extra_health = dict(health_body)
        extra_health["uptime"] = 1
        _reject(schemas["health.json"], extra_health)

    _run(app, scenario)


async def _reading_pages(
    client: httpx.AsyncClient,
    validator: Draft202012Validator,
    params: dict[str, str],
) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    cursor: str | None = f"/api/v1/plants/{_PLANT_ID}/readings"
    query: dict[str, str] | None = params
    while cursor is not None:
        response = await client.get(cursor, params=query)
        assert response.status_code == 200, response.text
        body = response.json()
        _accept(validator, body)
        pages.append(body)
        cursor = body["next"]
        query = None
    return pages
