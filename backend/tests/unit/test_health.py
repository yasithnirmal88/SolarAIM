import asyncio
from collections.abc import Callable

import httpx

from app.main import create_app


def _get(
    path: str,
    *,
    application_store_check: Callable[[], bool] | None = None,
    telemetry_store_check: Callable[[], bool] | None = None,
) -> httpx.Response:
    app = create_app(
        application_store_check=application_store_check,
        telemetry_store_check=telemetry_store_check,
    )

    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get(path)

    return asyncio.run(request())


def test_live_returns_200_with_no_database() -> None:
    response = _get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_ready_returns_503_when_application_store_is_down() -> None:
    response = _get(
        "/health/ready",
        application_store_check=lambda: False,
        telemetry_store_check=lambda: True,
    )

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "application": "down",
        "telemetry": "up",
    }


def test_ready_returns_503_when_telemetry_store_is_down() -> None:
    response = _get(
        "/health/ready",
        application_store_check=lambda: True,
        telemetry_store_check=lambda: False,
    )

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "application": "up",
        "telemetry": "down",
    }


def test_ready_returns_503_when_a_store_check_raises() -> None:
    def down() -> bool:
        raise ConnectionError("database is down")

    response = _get(
        "/health/ready",
        application_store_check=down,
        telemetry_store_check=lambda: True,
    )

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "application": "down",
        "telemetry": "up",
    }


def test_ready_returns_200_when_both_stores_are_up() -> None:
    response = _get(
        "/health/ready",
        application_store_check=lambda: True,
        telemetry_store_check=lambda: True,
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "application": "up",
        "telemetry": "up",
    }
