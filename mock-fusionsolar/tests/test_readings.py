import asyncio
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from mock_fusionsolar.loader.headers import ReportType
from mock_fusionsolar.loader.xlsx import LoadedReport, ReportRow, Value
from mock_fusionsolar.main import create_app
from mock_fusionsolar.model.catalog import build_catalog
from mock_fusionsolar.model.series import build_store
from mock_fusionsolar.replay.faults import FaultStore
from mock_fusionsolar.replay.readings import query_plant_readings
from mock_fusionsolar.settings import Settings

_REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
_TZ = "Asia/Colombo"
_ZONE = ZoneInfo(_TZ)
_PLANT_ID = "vallibel-dolahena-plant-1"
_INVERTER_ID = "BN2531044120"
_EMI_ID = "EM00102537258577"
_NOON = "2026-09-28T12:00:00+05:30"
_BEFORE_NOON = "2026-09-28T11:55:00+05:30"
_LISTS = ("strings", "inverters", "environment", "plant")
# 28 strings and the inverter share 161 rows; EMI 258; SmartLogger 263.
_FULL_DAY_ROWS = 28 * 161 + 161 + 258 + 263


def _settings(reports_dir: Path, replay_start: datetime) -> Settings:
    return Settings(
        reports_dir=reports_dir,
        plant_timezone=_TZ,
        default_clock_speed=0,
        replay_start=replay_start,
        _env_file=None,
    )


def _pages(
    app: Any, path: str, params: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    async def request() -> list[dict[str, Any]]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            pages: list[dict[str, Any]] = []
            cursor: str | None = path
            query = params
            while cursor is not None:
                response = await client.get(cursor, params=query)
                assert response.status_code == 200, response.text
                body = response.json()
                pages.append(body)
                cursor = body["next"]
                query = None
            return pages

    return asyncio.run(request())


def _rows(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for page in pages for name in _LISTS for row in page[name]]


def _at(hour: int, minute: int) -> datetime:
    return datetime(2026, 9, 28, hour, minute, tzinfo=_ZONE)


def _two_string_store():
    path = Path(
        "Inverter_BN2531044120_MDB1 - Inverter-01_"
        "22858218_20260928000000_20260928235959.xlsx"
    )
    rows = []
    for minute in (0, 5, 10):
        values: dict[str, Value] = {
            "site_name": "Vallibel Dolahena - Plant 1",
            "manage_object": "MDB 1 - Smart Logger/MDB1 - Inverter-01",
            "active_power_kw": 5.0,
            "status_text": "Grid connected",
            "daily_energy_kwh": 10.0,
            "internal_temp_c": 40.0,
            "pv1_current_a": 8.0,
            "pv1_voltage_v": 420.0,
            "pv2_current_a": 7.0,
            "pv2_voltage_v": 410.0,
        }
        rows.append(ReportRow(observed_at=_at(12, minute), values=values))
    report = LoadedReport(
        path=path,
        report_type=ReportType.INVERTER,
        covered_dates=[date(2026, 9, 28)],
        rows=rows,
    )
    catalog = build_catalog([report], _TZ, unmonitored_hint_max_current_a=1.0)
    return catalog, build_store([report])


def test_pages_pack_whole_timestamps_up_to_the_limit() -> None:
    catalog, store = _two_string_store()
    start = _at(12, 0)
    end = _at(12, 15)
    faults = FaultStore()

    packed = query_plant_readings(
        catalog,
        store,
        faults,
        _PLANT_ID,
        start,
        end,
        plant_timezone=_TZ,
        limit=6,
    )
    assert [row.observed_at.minute for row in packed.inverters] == [0, 5]
    assert len(packed.strings) == 4
    assert packed.next_from == _at(12, 10)

    tight = query_plant_readings(
        catalog,
        store,
        faults,
        _PLANT_ID,
        start,
        end,
        plant_timezone=_TZ,
        limit=2,
    )
    assert [row.observed_at.minute for row in tight.inverters] == [0]
    assert len(tight.strings) == 2
    assert len(tight.environment) == 0
    assert len(tight.plant) == 0
    assert tight.next_from == _at(12, 5)

    last = query_plant_readings(
        catalog,
        store,
        faults,
        _PLANT_ID,
        tight.next_from,
        end,
        plant_timezone=_TZ,
        limit=2,
    )
    assert {row.observed_at for row in last.strings} == {_at(12, 5)}
    assert last.next_from == _at(12, 10)


def test_rows_after_now_never_appear() -> None:
    now = datetime(2026, 9, 28, 12, 0, tzinfo=_ZONE)
    app = create_app(_settings(_REPORTS_DIR, now))
    path = f"/api/v1/plants/{_PLANT_ID}/readings"
    pages = _pages(
        app,
        path,
        {
            "from": "2026-09-28T00:00:00+05:30",
            "to": "2026-09-29T00:00:00+05:30",
        },
    )

    assert len(pages) == 1
    body = pages[0]
    assert body["plant_id"] == _PLANT_ID
    assert body["source_time"] == _NOON
    assert body["from"] == "2026-09-28T00:00:00+05:30"
    assert body["to"] == _NOON
    assert body["next"] is None
    rows = _rows(pages)
    assert rows
    assert all(row["observed_at"] < _NOON for row in rows)
    assert any(
        row["observed_at"] == _BEFORE_NOON and row["replayed"] is False
        for row in body["inverters"]
    )
    assert not any(row["observed_at"] == _NOON for row in rows)

    noon_string = [
        row
        for row in body["strings"]
        if row["id"] == f"{_INVERTER_ID}:PV5" and row["observed_at"] == _NOON
    ]
    assert noon_string == []
    before = next(
        row
        for row in body["strings"]
        if row["id"] == f"{_INVERTER_ID}:PV5" and row["observed_at"] == _BEFORE_NOON
    )
    assert set(before) == {
        "id",
        "observed_at",
        "current_a",
        "voltage_v",
        "replayed",
    }

    later = asyncio.run(_one(app, path, {
        "from": "2026-09-28T13:00:00+05:30",
        "to": "2026-09-28T14:00:00+05:30",
    }))
    assert later["to"] == _NOON
    assert later["next"] is None
    assert _rows([later]) == []

    zulu = _pages(
        app,
        path,
        {"from": "2026-09-27T18:30:00Z", "to": "2026-09-28T06:30:00Z"},
    )
    assert zulu[0]["from"] == "2026-09-28T00:00:00+05:30"
    assert zulu[0]["to"] == _NOON
    assert _rows(zulu) == rows


def test_pagination_cursor_does_not_split_an_observed_at() -> None:
    # Paused at the next local midnight, so the whole covered day is visible.
    now = datetime(2026, 9, 29, 0, 0, tzinfo=_ZONE)
    app = create_app(_settings(_REPORTS_DIR, now))
    path = f"/api/v1/plants/{_PLANT_ID}/readings"
    pages = _pages(
        app,
        path,
        {
            "from": "2026-09-28T00:00:00+05:30",
            "to": "2026-09-29T00:00:00+05:30",
        },
    )

    assert len(pages) >= 2
    assert pages[-1]["next"] is None
    counts = [_count(page) for page in pages]
    assert all(count <= 5000 for count in counts)
    assert sum(counts) == _FULL_DAY_ROWS
    assert sum(len(page["strings"]) for page in pages) == 28 * 161
    assert sum(len(page["inverters"]) for page in pages) == 161
    assert sum(len(page["environment"]) for page in pages) == 258
    assert sum(len(page["plant"]) for page in pages) == 263

    seen: dict[str, int] = {}
    for index, page in enumerate(pages):
        stamps = {row["observed_at"] for row in _rows([page])}
        assert stamps.isdisjoint(seen)
        seen.update(dict.fromkeys(stamps, index))
        if index == 0:
            continue
        previous = pages[index - 1]
        assert max(row["observed_at"] for row in _rows([previous])) < min(stamps)
        assert page["from"] == min(stamps)
        assert isinstance(previous["next"], str)
        assert previous["next"].startswith(f"/api/v1/plants/{_PLANT_ID}/readings?")
        assert "://" not in previous["next"]

    rows = _rows(pages)
    assert all(row["replayed"] is False for row in rows)
    (pv5,) = [
        row
        for row in rows
        if row["id"] == f"{_INVERTER_ID}:PV5" and row["observed_at"] == _NOON
    ]
    assert pv5["current_a"] == 0.0
    assert {row["id"] for page in pages for row in page["inverters"]} == {_INVERTER_ID}
    assert {row["id"] for page in pages for row in page["plant"]} == {"mdb1"}
    assert {row["id"] for page in pages for row in page["environment"]} == {_EMI_ID}


def test_from_and_to_require_an_offset_and_a_forward_window(
    tmp_path: Path,
) -> None:
    app = create_app(
        _settings(tmp_path, datetime(2026, 9, 28, tzinfo=_ZONE))
    )
    path = f"/api/v1/plants/{_PLANT_ID}/readings"

    async def request() -> list[int]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            naive = await client.get(
                path,
                params={
                    "from": "2026-09-28T00:00:00",
                    "to": "2026-09-28T01:00:00+05:30",
                },
            )
            naive_to = await client.get(
                path,
                params={
                    "from": "2026-09-28T00:00:00+05:30",
                    "to": "2026-09-28T01:00:00",
                },
            )
            missing = await client.get(
                path, params={"from": "2026-09-28T00:00:00+05:30"}
            )
            equal = await client.get(
                path,
                params={
                    "from": "2026-09-28T00:00:00+05:30",
                    "to": "2026-09-28T00:00:00+05:30",
                },
            )
            backward = await client.get(
                path,
                params={
                    "from": "2026-09-28T02:00:00+05:30",
                    "to": "2026-09-28T01:00:00+05:30",
                },
            )
            missing_plant = await client.get(
                path,
                params={
                    "from": "2026-09-28T00:00:00+05:30",
                    "to": "2026-09-28T01:00:00+05:30",
                },
            )
            return [
                naive.status_code,
                naive_to.status_code,
                missing.status_code,
                equal.status_code,
                backward.status_code,
                missing_plant.status_code,
            ]

    assert asyncio.run(request()) == [422, 422, 422, 422, 422, 404]


def _count(page: dict[str, Any]) -> int:
    return sum(len(page[name]) for name in _LISTS)


async def _one(app: Any, path: str, params: dict[str, str]) -> dict[str, Any]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        response = await client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()
