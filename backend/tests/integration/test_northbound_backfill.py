"""Backfill through the Northbound fixture client onto a mapped string."""

import json
import socket
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.cli import ingest
from app.cli.__main__ import main
from app.core.config import get_settings
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.ingestion import IngestionCycle
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.services.assets.mapping import AssetMappingService
from app.sources.northbound import NorthboundClient
from tests.conftest import AssetFactory

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "northbound"
# Fixture collectTime is 2026-09-28 07:35Z. Fixture currentTime is 08:30Z.
# These bounds are that Asia/Colombo local day, with offsets, so backfill
# does not need a timezone on the Northbound plant asset. The command caps
# the end at the floored source time. ADR-0008 limits one history call to
# three days; fetch_history already yields one day, so --from/--to is enough.
_FROM = "2026-09-27T18:30:00+00:00"
_TO = "2026-09-28T18:30:00+00:00"
_WINDOW_START = datetime(2026, 9, 27, 18, 30, tzinfo=UTC)
_WINDOW_END = datetime(2026, 9, 28, 8, 30, tzinfo=UTC)
_PLANT_CODE = "vallibel-dolahena-plant-1"
_INVERTER_CODE = "mdb1-inverter-01"
_STRING_CODE = "mdb1-inverter-01-pv01"
_NB_PLANT = "vallibel-dolahena-plant-1"
_NB_INVERTER = "2531044120"
_NB_STRING = "2531044120:PV1"


def test_northbound_fixture_backfill_keeps_the_mock_column(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_sockets(monkeypatch)
    string_id, inverter_id, plant_id = _mapped_string(committed_application_sessions)
    client = _fixture_client()
    monkeypatch.setattr(ingest, "get_source_client", lambda _settings: client)
    try:
        code = main(["backfill", "--from", _FROM, "--to", _TO])
        captured = capsys.readouterr()
        assert code == 0, captured.err
        assert "skipped=false status=succeeded" in captured.out
        assert captured.out.count("readings_stored=3") == 1

        cycles = _cycles(committed_application_sessions)
        assert len(cycles) == 1
        cycle = cycles[0]
        assert cycle.source_key == "northbound"
        assert cycle.status == "succeeded"
        assert (cycle.window_start, cycle.window_end) == (_WINDOW_START, _WINDOW_END)
        _assert_readings(string_id, inverter_id, plant_id)
        _assert_mock_columns(
            committed_application_sessions, string_id, inverter_id, plant_id
        )

        code = main(["backfill", "--from", _FROM, "--to", _TO])
        captured = capsys.readouterr()
        assert code == 0, captured.err
        assert captured.out.count("skipped=true") == 1
        assert "skipped=false" not in captured.out
        assert [row.id for row in _cycles(committed_application_sessions)] == [
            cycle.id
        ]
        _assert_readings(string_id, inverter_id, plant_id)
        _assert_mock_columns(
            committed_application_sessions, string_id, inverter_id, plant_id
        )

        code = main(["rebuild-baselines"])
        captured = capsys.readouterr()
        assert code == 0, captured.err
        # State 512 is "Grid-connected", which normalises to producing, so
        # this one sample is eligible. Coverage stays 0/1: the minimum is 12.
        assert captured.out.strip() == (
            f"code={_PLANT_CODE} version=1 "
            "window=2026-07-30T07:35:00+00:00..2026-09-28T07:35:00+00:00 "
            "samples_used=1 cells_written=1 coverage=0/1 "
            f"insufficient={_STRING_CODE} no_samples=0"
        )
    finally:
        client.close()


def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*_args: object, **_kwargs: object) -> socket.socket:
        raise AssertionError("northbound tests must not open a socket")

    monkeypatch.setattr(socket, "create_connection", _blocked)


def _mapped_string(
    factory: sessionmaker[Session],
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    with factory() as session:
        assets = AssetFactory(session)
        plant = assets.plant(
            code=_PLANT_CODE,
            name="Vallibel Dolahena - Plant 1",
            timezone="Asia/Colombo",
            source_key="mock",
            source_asset_id="mock-plant",
        )
        inverter = assets.inverter(
            plant,
            code=_INVERTER_CODE,
            name="MDB1 - Inverter-01",
            source_key="mock",
            source_asset_id="mock-inv",
        )
        solar_string = assets.string(
            inverter,
            code=_STRING_CODE,
            name="PV1",
            input_index=1,
            source_key="mock",
            source_asset_id="mock-pv",
            monitored=True,
        )
        mappings = AssetMappingService(session)
        mappings.confirm("plant", plant.id, "northbound", _NB_PLANT)
        mappings.confirm("inverter", inverter.id, "northbound", _NB_INVERTER)
        mappings.confirm("string", solar_string.id, "northbound", _NB_STRING)
        session.commit()
        return solar_string.id, inverter.id, plant.id


def _fixture_client() -> NorthboundClient:
    settings = get_settings().model_copy(
        update={
            "source_adapter": "northbound",
            "northbound_base_url": "https://nbi.example.test",
            "northbound_user_name": SecretStr("nb-user-example"),
            "northbound_system_code": SecretStr("nb-system-code-example"),
        }
    )
    return NorthboundClient(
        settings,
        client=httpx.Client(transport=httpx.MockTransport(_recorded)),
        sleep=lambda _delay: None,
    )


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
    if path == "/thirdData/getDevHistoryKpi":
        body = json.loads(request.content.decode("utf-8"))
        if body.get("devTypeId") == 10:
            return _response("dev-history-emi.json")
        return _response("dev-history-inverter.json")
    return httpx.Response(404)


def _response(name: str) -> httpx.Response:
    recorded = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    headers = recorded["headers"]
    body = recorded["body"]
    assert isinstance(headers, dict)
    assert isinstance(body, dict)
    return httpx.Response(200, headers=headers, json=body)


def _cycles(factory: sessionmaker[Session]) -> list[IngestionCycle]:
    with factory() as session:
        return list(
            session.scalars(
                select(IngestionCycle).order_by(IngestionCycle.window_start)
            ).all()
        )


def _assert_readings(
    string_id: uuid.UUID,
    inverter_id: uuid.UUID,
    plant_id: uuid.UUID,
) -> None:
    with get_telemetry_session_factory()() as session:
        strings = list(session.scalars(select(StringReading)).all())
        inverters = list(session.scalars(select(InverterReading)).all())
        environment = list(session.scalars(select(EnvironmentReading)).all())
    assert len(strings) == 1
    assert strings[0].string_id == string_id
    assert strings[0].source_key == "northbound"
    assert len(inverters) == 1
    assert inverters[0].inverter_id == inverter_id
    assert inverters[0].source_key == "northbound"
    assert len(environment) == 1
    assert environment[0].plant_id == plant_id
    assert environment[0].source_key == "northbound"


def _assert_mock_columns(
    factory: sessionmaker[Session],
    string_id: uuid.UUID,
    inverter_id: uuid.UUID,
    plant_id: uuid.UUID,
) -> None:
    with factory() as session:
        solar_string = session.get(SolarString, string_id)
        inverter = session.get(Inverter, inverter_id)
        plant = session.get(Plant, plant_id)
        assert solar_string is not None
        assert solar_string.source_key == "mock"
        assert solar_string.source_asset_id == "mock-pv"
        assert solar_string.code == _STRING_CODE
        assert inverter is not None
        assert inverter.source_key == "mock"
        assert inverter.source_asset_id == "mock-inv"
        assert plant is not None
        assert plant.source_key == "mock"
        assert plant.source_asset_id == "mock-plant"
