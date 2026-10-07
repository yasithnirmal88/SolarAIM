import asyncio
from pathlib import Path

import httpx
import pytest

from mock_fusionsolar.main import create_app
from mock_fusionsolar.settings import Settings


def _health(reports_dir: Path) -> httpx.Response:
    app = create_app(settings=Settings(reports_dir=reports_dir, _env_file=None))

    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get("/api/v1/health")

    return asyncio.run(request())


def test_app_starts_with_an_empty_reports_dir_and_reports_zero_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "REPORTS_DIR",
        "PLANT_TIMEZONE",
        "DEFAULT_CLOCK_SPEED",
        "REPLAY_START",
    ):
        monkeypatch.delenv(name, raising=False)

    response = _health(tmp_path)

    assert response.status_code == 200
    assert response.json() == {
        "loaded_files": 0,
        "row_counts": {},
        "date_coverage": [],
    }


def test_health_reports_loaded_rows_and_covered_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "REPORTS_DIR",
        "PLANT_TIMEZONE",
        "DEFAULT_CLOCK_SPEED",
        "REPLAY_START",
    ):
        monkeypatch.delenv(name, raising=False)

    reports = Path(__file__).resolve().parents[1] / "reports"
    response = _health(reports)

    assert response.status_code == 200
    assert response.json() == {
        "loaded_files": 3,
        "row_counts": {"emi": 258, "inverter": 161, "smartlogger": 263},
        "date_coverage": ["2026-09-28"],
    }
