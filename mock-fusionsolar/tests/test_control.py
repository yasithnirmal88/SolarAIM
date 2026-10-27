import asyncio
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from mock_fusionsolar.main import create_app
from mock_fusionsolar.settings import Settings

_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_REPORTS = Path(__file__).resolve().parents[1] / "reports"
_INVERTER = next((_REPORTS / "Inverter").glob("*.xlsx"))
_PLANT_ID = "vallibel-dolahena-plant-1"
_PV1 = "BN2531044120:PV1"
_PV2 = "BN2531044120:PV2"
_NOON = "2026-09-28T12:00:00+05:30"
_NOON_END = "2026-09-28T12:05:00+05:30"
_ORIGIN = datetime(2026, 9, 28, tzinfo=_ZONE)


class _Wall:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def advance(self, delta: timedelta) -> None:
        self.moment += delta


def _settings(
    reports_dir: Path,
    replay_start: datetime | None,
    speed: int = 0,
) -> Settings:
    return Settings(
        reports_dir=reports_dir,
        plant_timezone=_TZ,
        default_clock_speed=speed,
        replay_start=replay_start,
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


def _reading(body: dict[str, Any], string_id: str) -> dict[str, Any]:
    rows = [row for row in body["strings"] if row["id"] == string_id]
    assert len(rows) == 1
    return rows[0]


def _window() -> dict[str, str]:
    return {"from": _NOON, "to": _NOON_END}


async def _noon(client: httpx.AsyncClient) -> dict[str, Any]:
    response = await client.get(
        f"/api/v1/plants/{_PLANT_ID}/readings", params=_window()
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(autouse=True)
def _clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "REPORTS_DIR",
        "PLANT_TIMEZONE",
        "DEFAULT_CLOCK_SPEED",
        "REPLAY_START",
    ):
        monkeypatch.delenv(name, raising=False)


def test_clock_speed_change_does_not_jump_simulated_time(tmp_path: Path) -> None:
    wall = _Wall(datetime(2026, 1, 1, tzinfo=timezone.utc))
    app = create_app(_settings(tmp_path, _ORIGIN, speed=1), wall_clock=wall)

    async def scenario(client: httpx.AsyncClient) -> None:
        opened = await client.get("/api/v1/time")
        assert opened.status_code == 200
        assert opened.json() == {
            "now": "2026-09-28T00:00:00+05:30",
            "speed": 1,
            "paused": False,
            "replay_start": "2026-09-28T00:00:00+05:30",
            "replay_end": None,
        }

        wall.advance(timedelta(minutes=10))
        moved = (await client.get("/api/v1/time")).json()
        assert moved["now"] == "2026-09-28T00:10:00+05:30"

        changed = await client.post("/api/v1/control/clock", json={"speed": 12})
        assert changed.status_code == 200
        assert changed.json()["now"] == moved["now"]
        assert changed.json()["speed"] == 12
        assert changed.json()["paused"] is False
        assert changed.json()["replay_start"] == "2026-09-28T00:00:00+05:30"
        assert (await client.get("/api/v1/time")).json() == changed.json()

        wall.advance(timedelta(minutes=5))
        assert (await client.get("/api/v1/time")).json()["now"] == (
            "2026-09-28T01:10:00+05:30"
        )

        paused = await client.post("/api/v1/control/clock", json={"speed": 0})
        assert paused.json()["paused"] is True
        assert paused.json()["now"] == "2026-09-28T01:10:00+05:30"
        wall.advance(timedelta(hours=2))
        assert (await client.get("/api/v1/time")).json()["now"] == paused.json()["now"]

        untouched = await client.post("/api/v1/control/clock", json={})
        assert untouched.json() == (await client.get("/api/v1/time")).json()

        rejected = await client.post("/api/v1/control/clock", json={"speed": 7})
        assert rejected.status_code == 422
        assert (await client.get("/api/v1/time")).json() == untouched.json()

    _run(app, scenario)


def test_jump_to_sets_now_and_rejects_a_missing_offset(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, _ORIGIN, speed=12))

    async def scenario(client: httpx.AsyncClient) -> None:
        jumped = await client.post(
            "/api/v1/control/clock",
            json={"jump_to": "2026-09-28T15:30:00+05:30"},
        )
        assert jumped.status_code == 200
        # The clock keeps running at 12x after the jump, so "now" is a few microseconds later.
        jumped_now = datetime.fromisoformat(jumped.json()["now"])
        target = datetime.fromisoformat("2026-09-28T15:30:00+05:30")
        assert jumped_now.utcoffset() == target.utcoffset()
        assert timedelta(0) <= jumped_now - target < timedelta(seconds=5)
        assert jumped.json()["replay_start"] == "2026-09-28T00:00:00+05:30"
        assert jumped.json()["speed"] == 12
        assert jumped.json()["paused"] is False

        both = await client.post(
            "/api/v1/control/clock",
            json={"speed": 0, "jump_to": "2026-09-28T06:30:00Z"},
        )
        assert both.json()["now"] == "2026-09-28T12:00:00+05:30"
        assert both.json()["speed"] == 0
        assert both.json()["paused"] is True

        naive = await client.post(
            "/api/v1/control/clock",
            json={"jump_to": "2026-09-28T16:00:00"},
        )
        assert naive.status_code == 422
        assert (await client.get("/api/v1/time")).json()["now"] == both.json()["now"]

    _run(app, scenario)


def test_time_stays_unavailable_until_a_clock_exists_and_faults_still_list(
    tmp_path: Path,
) -> None:
    app = create_app(_settings(tmp_path, None))

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await client.get("/api/v1/time")).status_code == 503
        assert (
            await client.post("/api/v1/control/clock", json={"speed": 0})
        ).status_code == 503

        created = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "disconnect",
                "factor": 0.0,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert created.status_code == 201
        listed = (await client.get("/api/v1/control/faults")).json()
        assert listed["faults"] == [created.json()]
        assert listed["clouds"] == []

    _run(app, scenario)


def test_faults_and_clouds_change_readings_until_removed() -> None:
    now = datetime(2026, 9, 28, 12, 5, tzinfo=_ZONE)
    app = create_app(_settings(_REPORTS, now))

    async def scenario(client: httpx.AsyncClient) -> None:
        baseline = await _noon(client)
        pv1 = _reading(baseline, _PV1)
        pv2 = _reading(baseline, _PV2)
        assert pv1["current_a"] > 1
        assert pv2["current_a"] > 1
        assert pv1["replayed"] is False

        created = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "multiplier",
                "factor": 0.5,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert created.status_code == 201
        listed = (await client.get("/api/v1/control/faults")).json()
        assert listed == {"faults": [created.json()], "clouds": []}

        faulted = _reading(await _noon(client), _PV1)
        assert faulted["current_a"] == pytest.approx(pv1["current_a"] * 0.5)
        assert faulted["voltage_v"] == pv1["voltage_v"]
        assert _reading(await _noon(client), _PV2)["current_a"] == pv2["current_a"]

        removed = await client.delete(f"/api/v1/control/faults/{created.json()['id']}")
        assert removed.status_code == 204
        assert (await client.get("/api/v1/control/faults")).json() == {
            "faults": [],
            "clouds": [],
        }
        assert _reading(await _noon(client), _PV1)["current_a"] == pv1["current_a"]
        missing = await client.delete(f"/api/v1/control/faults/{created.json()['id']}")
        assert missing.status_code == 404

        disconnected = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "disconnect",
                "factor": 1.0,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert disconnected.status_code == 201
        off = _reading(await _noon(client), _PV1)
        assert off["current_a"] == 0.0
        assert off["voltage_v"] == pv1["voltage_v"]
        await client.delete(f"/api/v1/control/faults/{disconnected.json()['id']}")

        cloud = await client.post(
            "/api/v1/control/cloud",
            json={
                "string_ids": [_PV1, _PV2, _PV1],
                "factor": 0.5,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert cloud.status_code == 201
        assert cloud.json()["string_ids"] == [_PV1, _PV2]
        shaded = await _noon(client)
        assert _reading(shaded, _PV1)["current_a"] == pytest.approx(
            pv1["current_a"] * 0.5
        )
        assert _reading(shaded, _PV1)["voltage_v"] == pv1["voltage_v"]
        assert _reading(shaded, _PV2)["current_a"] == pytest.approx(
            pv2["current_a"] * 0.5
        )
        assert (await client.get("/api/v1/control/faults")).json()["clouds"] == [
            cloud.json()
        ]

        backward = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "multiplier",
                "factor": 0.5,
                "from": _NOON_END,
                "until": _NOON,
            },
        )
        naive = await client.post(
            "/api/v1/control/cloud",
            json={
                "string_ids": [_PV1],
                "factor": 0.5,
                "from": "2026-09-28T12:00:00",
                "until": _NOON_END,
            },
        )
        unknown = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "open",
                "factor": 0.5,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert [backward.status_code, naive.status_code, unknown.status_code] == [
            422,
            422,
            422,
        ]

    _run(app, scenario)


def test_reload_rereads_reports_and_keeps_the_clock_and_faults(
    tmp_path: Path,
) -> None:
    now = datetime(2026, 9, 28, 12, 5, tzinfo=_ZONE)
    app = create_app(_settings(tmp_path, now))

    async def scenario(client: httpx.AsyncClient) -> None:
        before = (await client.get("/api/v1/time")).json()
        assert before["now"] == _NOON_END
        assert before["replay_end"] is None
        assert before["paused"] is True

        created = await client.post(
            "/api/v1/control/faults",
            json={
                "string_id": _PV1,
                "kind": "multiplier",
                "factor": 0.5,
                "from": _NOON,
                "until": _NOON_END,
            },
        )
        assert created.status_code == 201
        assert (
            await client.get(
                f"/api/v1/plants/{_PLANT_ID}/readings", params=_window()
            )
        ).status_code == 404

        shutil.copy(_INVERTER, tmp_path / _INVERTER.name)
        reloaded = await client.post("/api/v1/control/reload")
        assert reloaded.status_code == 200
        assert reloaded.json() == {
            "loaded_files": 1,
            "date_coverage": ["2026-09-28"],
        }

        after = (await client.get("/api/v1/time")).json()
        assert after["now"] == before["now"]
        assert after["speed"] == before["speed"]
        assert after["paused"] is True
        assert after["replay_start"] == before["replay_start"]
        assert after["replay_end"] == "2026-09-29T00:00:00+05:30"
        assert (await client.get("/api/v1/control/faults")).json()["faults"] == [
            created.json()
        ]

        faulted = _reading(await _noon(client), _PV1)
        await client.delete(f"/api/v1/control/faults/{created.json()['id']}")
        restored = _reading(await _noon(client), _PV1)
        assert restored["current_a"] > 1
        assert faulted["current_a"] == pytest.approx(restored["current_a"] * 0.5)
        assert faulted["voltage_v"] == restored["voltage_v"]

    _run(app, scenario)


def test_ui_is_a_static_page(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, None))

    async def scenario(client: httpx.AsyncClient) -> None:
        page = await client.get("/ui/index.html")
        script = await client.get("/ui/app.js")
        mounted = await client.get("/ui/")
        assert page.status_code == 200
        assert "text/html" in page.headers["content-type"]
        assert script.status_code == 200
        assert mounted.status_code == 200
        for marker in (
            'id="jump-form"',
            'id="fault-form"',
            'id="cloud-form"',
            'id="fault-list"',
            'id="cloud-list"',
            'data-speed="0"',
            'data-speed="1"',
            'data-speed="12"',
            'data-speed="60"',
            'id="reload"',
        ):
            assert marker in page.text
        for path in (
            "/api/v1/time",
            "/api/v1/control/clock",
            "/api/v1/control/faults",
            "/api/v1/control/cloud",
            "/api/v1/control/reload",
        ):
            assert path in script.text

    _run(app, scenario)
