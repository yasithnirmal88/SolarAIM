import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.operations.service import _close_source
from app.sources.base import SourceContractError
from app.sources.fake import FakeSourceClient
from app.sources.fake.adapter import DEFAULT_FIXTURES_DIR
from app.sources.northbound import NorthboundClient
from app.sources.registry import get_source_client


def _settings(source_adapter: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
        "source_adapter": source_adapter,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _fixture(name: str) -> object:
    return json.loads((DEFAULT_FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_registry_returns_fake_adapter_when_selected() -> None:
    client = get_source_client(_settings("fake"))

    assert isinstance(client, FakeSourceClient)
    assert client.source_key == "fake"
    assert get_source_client(_settings("fake")) is not client


def _northbound_settings(base_url: str = "https://nbi.example.test") -> Settings:
    return _settings(
        "northbound",
        northbound_base_url=base_url,
        northbound_user_name="nb-user-example",
        northbound_system_code="nb-system-code-example",
    )


def test_registry_returns_the_northbound_client() -> None:
    client = get_source_client(_northbound_settings())

    assert isinstance(client, NorthboundClient)
    assert client.source_key == "northbound"


def test_registry_reuses_one_northbound_client() -> None:
    settings = _northbound_settings()
    first = get_source_client(settings)
    second = get_source_client(settings)

    assert first is second

    other = get_source_client(_northbound_settings("https://other.example.test"))

    assert other is not first
    assert isinstance(other, NorthboundClient)
    assert get_source_client(_northbound_settings("https://other.example.test")) is other


def test_closing_an_operations_source_leaves_the_shared_client_open() -> None:
    client = get_source_client(
        _northbound_settings("https://keep-open.example.test")
    )
    mock = get_source_client(_settings("mock"))

    _close_source(client)
    _close_source(mock)

    assert client._client.is_closed is False
    assert mock._client.is_closed is True


def test_fake_returns_fixture_assets() -> None:
    assets = FakeSourceClient().fetch_assets()

    assert [(a.kind, a.source_asset_id, a.code) for a in assets] == [
        (row["kind"], row["source_asset_id"], row["code"])
        for row in _fixture("assets.json")
    ]
    assert assets[1].parent_source_asset_id == "vallibel-dolahena-plant-1"
    assert assets[1].extra == {"logger_code": "mdb1"}
    pv5 = next(a for a in assets if a.source_asset_id == "BN2531044120:PV5")
    assert pv5.kind == "string"
    assert pv5.monitored_hint is False


def test_fake_readings_are_cut_to_the_half_open_window() -> None:
    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 35, tzinfo=UTC)

    batch = FakeSourceClient().fetch_readings(start, end)

    assert batch.source_key == "fake"
    assert (batch.window_start, batch.window_end) == (start, end)
    assert batch.source_time == datetime(2026, 9, 28, 8, 0, tzinfo=UTC)
    assert {r.observed_at for r in batch.strings} == {start}
    assert [r.source_asset_id for r in batch.strings] == [
        "BN2531044120:PV1",
        "BN2531044120:PV2",
        "BN2531044120:PV5",
    ]
    assert batch.strings[0].current_a == 8.52
    assert batch.strings[0].quality == "ok"
    assert [r.active_power_kw for r in batch.inverters] == [42.0]
    assert [r.irradiance_w_m2 for r in batch.environment] == [795.0]
    assert [r.total_yield_kwh for r in batch.plant] == [51234.6]


def test_fake_history_yields_day_sized_batches() -> None:
    start = datetime(2026, 9, 27, tzinfo=UTC)
    end = datetime(2026, 9, 29, tzinfo=UTC)

    batches = list(FakeSourceClient().fetch_history(start, end))

    assert [(b.window_start, b.window_end) for b in batches] == [
        (start, datetime(2026, 9, 28, tzinfo=UTC)),
        (datetime(2026, 9, 28, tzinfo=UTC), end),
    ]
    assert [len(b.strings) for b in batches] == [3, 6]
    assert [len(b.plant) for b in batches] == [0, 2]


def test_fake_health_reports_the_fixture_clock() -> None:
    health = FakeSourceClient().health()

    assert health.ok is True
    assert health.source_time == datetime(2026, 9, 28, 8, 0, tzinfo=UTC)


def test_fake_returns_copies_not_shared_rows() -> None:
    client = FakeSourceClient()
    start = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
    end = datetime(2026, 9, 28, 7, 35, tzinfo=UTC)

    client.fetch_readings(start, end).strings[0].current_a = 0.0

    assert client.fetch_readings(start, end).strings[0].current_a == 8.52


def test_unreadable_fixtures_raise_contract_error(tmp_path: Path) -> None:
    (tmp_path / "assets.json").write_text('[{"kind": "logger"}]', encoding="utf-8")
    (tmp_path / "readings.json").write_text("{}", encoding="utf-8")

    with pytest.raises(SourceContractError):
        FakeSourceClient(tmp_path)
