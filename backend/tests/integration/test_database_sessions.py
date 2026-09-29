import asyncio
from collections.abc import Callable, Iterator

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, get_telemetry_session
from app.main import create_app

_PROBE = "solaraim_session_probe"
SessionProvider = Callable[[], Iterator[Session]]


def _request_ready() -> httpx.Response:
    app = create_app()

    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get("/health/ready")

    return asyncio.run(request())


def test_ready_uses_both_store_engines() -> None:
    response = _request_ready()

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "application": "up",
        "telemetry": "up",
    }


def test_application_and_telemetry_sessions_are_independent() -> None:
    app_dependency = get_app_session()
    telemetry_dependency = get_telemetry_session()
    app_session = next(app_dependency)
    telemetry_session = next(telemetry_dependency)
    try:
        app_name = app_session.execute(text("SELECT current_database()")).scalar_one()
        telemetry_name = telemetry_session.execute(
            text("SELECT current_database()")
        ).scalar_one()
    finally:
        app_dependency.close()
        telemetry_dependency.close()

    assert app_name == "solaraim_app_test"
    assert telemetry_name == "solaraim_telemetry_test"


@pytest.mark.parametrize(
    "open_session",
    [get_app_session, get_telemetry_session],
)
def test_session_rolls_back_on_error(open_session: SessionProvider) -> None:
    setup = open_session()
    session = next(setup)
    try:
        session.execute(text(f"DROP TABLE IF EXISTS {_PROBE}"))
        session.execute(text(f"CREATE TABLE {_PROBE} (n integer)"))
        session.commit()
    finally:
        setup.close()

    writer = open_session()
    writing = next(writer)
    try:
        writing.execute(
            text(f"INSERT INTO {_PROBE} (n) VALUES (:n)"),
            {"n": 1},
        )
        reader = open_session()
        reading = next(reader)
        try:
            visible = reading.execute(
                text(f"SELECT count(*) FROM {_PROBE}")
            ).scalar_one()
        finally:
            reader.close()
        assert visible == 0
        with pytest.raises(RuntimeError, match="request failed"):
            writer.throw(RuntimeError("request failed"))
    finally:
        writer.close()

    checker = open_session()
    checking = next(checker)
    try:
        remaining = checking.execute(
            text(f"SELECT count(*) FROM {_PROBE}")
        ).scalar_one()
        checking.execute(text(f"DROP TABLE {_PROBE}"))
        checking.commit()
    finally:
        checker.close()

    assert remaining == 0
