import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import get_settings
from app.main import create_app
from app.models.application.alert import Alert
from app.models.application.baseline import BaselineProfile
from app.models.application.ingestion import IngestionCycle
from app.models.application.user import User
from app.models.telemetry.readings import (
    EnvironmentReading,
    PlantReading,
    StringReading,
)
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from app.services.baseline.buckets import irradiance_bucket, local_hour, local_month
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_PLANTS = "/api/v1/plants"
_INVERTERS = "/api/v1/inverters"
_STRINGS = "/api/v1/strings"
_MISSING = uuid.UUID("00000000-0000-0000-0000-000000000001")
_RANGE = {
    "from": "2026-01-15T00:00:00+00:00",
    "to": "2026-01-16T00:00:00+00:00",
}
_START = datetime(2026, 1, 15, tzinfo=UTC)
_END = datetime(2026, 1, 16, tzinfo=UTC)
_MATCHED = datetime(2026, 1, 15, 5, 30, tzinfo=UTC)
_UNMATCHED = datetime(2026, 1, 15, 8, 30, tzinfo=UTC)
_IRRADIANCE = 850.0
_EXPECTED_A = 8.0


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def headers(application_session: Session, client: TestClient) -> dict[str, str]:
    password = os.environ["SEED_MASTER_PASSWORD"]
    user = UserRepository(application_session).add(
        User(
            id=user_id(MASTER_USERNAME),
            username=MASTER_USERNAME,
            email=None,
            password_hash=hash_password(password),
            active=True,
        )
    )
    assign_role(application_session, user.id)
    application_session.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": MASTER_USERNAME, "password": password},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _alert(
    session: Session,
    string_id: uuid.UUID,
    fingerprint: str,
    status: str,
) -> None:
    session.add(
        Alert(
            string_id=string_id,
            fingerprint=fingerprint,
            status=status,
            severity="medium",
            first_detected_at=_MATCHED,
            confirmed_at=_MATCHED,
            last_seen_at=_MATCHED,
        )
    )


def _cycle(
    session: Session, source_key: str, window_start: datetime
) -> IngestionCycle:
    cycle = IngestionCycle(
        source_key=source_key,
        window_start=window_start,
        window_end=window_start + timedelta(minutes=10),
        started_at=window_start,
        status="succeeded",
    )
    session.add(cycle)
    session.flush()
    return cycle


def _reading(
    session: Session,
    string_id: uuid.UUID,
    observed_at: datetime,
    current_a: float,
    voltage_v: float | None = 600.0,
) -> None:
    session.add(
        StringReading(
            string_id=string_id,
            observed_at=observed_at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            current_a=current_a,
            voltage_v=voltage_v,
            quality="ok",
        )
    )


def _environment(
    session: Session,
    plant_id: uuid.UUID,
    observed_at: datetime,
    irradiance: float,
) -> None:
    session.add(
        EnvironmentReading(
            plant_id=plant_id,
            observed_at=observed_at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            irradiance_w_m2=irradiance,
            ambient_temp_c=31.0,
            module_temp_c=44.0,
            wind_speed_ms=1.2,
        )
    )


def _baseline_cell(
    session: Session,
    string_id: uuid.UUID,
    observed_at: datetime,
    timezone: str,
) -> None:
    settings = get_settings()
    session.add(
        BaselineProfile(
            string_id=string_id,
            irradiance_bucket=irradiance_bucket(
                _IRRADIANCE, settings.baseline_irradiance_bucket_w_m2
            ),
            hour_of_day_local=local_hour(observed_at, timezone),
            month=local_month(observed_at, timezone),
            version=1,
            expected_current_a=_EXPECTED_A,
            p10_current_a=7.0,
            p90_current_a=9.0,
            sample_count=settings.baseline_min_samples,
            built_from_start=observed_at - timedelta(days=30),
            built_from_end=observed_at,
            built_at=observed_at,
            effective=True,
        )
    )


@pytest.mark.parametrize(
    "path",
    [
        _PLANTS,
        f"{_PLANTS}/{_MISSING}",
        f"{_PLANTS}/{_MISSING}/inverters",
        f"{_INVERTERS}/{_MISSING}",
        f"{_INVERTERS}/{_MISSING}/strings",
        f"{_STRINGS}/{_MISSING}",
        f"{_STRINGS}/{_MISSING}/readings",
        f"{_PLANTS}/{_MISSING}/environment",
        f"{_PLANTS}/{_MISSING}/latest",
        f"{_PLANTS}/{_MISSING}/string-snapshot",
        f"{_PLANTS}/{_MISSING}/plant-reading",
        f"{_PLANTS}/{_MISSING}/plant-readings",
    ],
)
def test_missing_token_is_unauthenticated(
    client: TestClient, path: str
) -> None:
    response = client.get(path, params=_RANGE)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_lists_are_scoped_and_string_get_is_global(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant_a = asset_factory.plant(code="plant-a")
    plant_b = asset_factory.plant(code="plant-b")
    inverter_a = asset_factory.inverter(plant_a, code="inv-a")
    inverter_b = asset_factory.inverter(plant_b, code="inv-b")
    string_a = asset_factory.string(inverter_a, code="pv-a")
    string_b = asset_factory.string(inverter_b, code="pv-b")
    application_session.commit()

    plants = client.get(_PLANTS, headers=headers)
    assert plants.status_code == 200
    assert {row["id"] for row in plants.json()} == {
        str(plant_a.id),
        str(plant_b.id),
    }

    inverters = client.get(f"{_PLANTS}/{plant_a.id}/inverters", headers=headers)
    assert inverters.status_code == 200
    assert [row["id"] for row in inverters.json()] == [str(inverter_a.id)]

    nested_plant = client.get(
        f"{_PLANTS}/{string_b.id}/inverters", headers=headers
    )
    assert nested_plant.status_code == 404

    inverter = client.get(f"{_INVERTERS}/{inverter_a.id}", headers=headers)
    assert inverter.status_code == 200
    assert inverter.json()["plant_id"] == str(plant_a.id)
    assert inverter.json()["code"] == "inv-a"

    foreign_inverter = client.get(f"{_INVERTERS}/{string_b.id}", headers=headers)
    assert foreign_inverter.status_code == 404

    strings = client.get(f"{_INVERTERS}/{inverter_a.id}/strings", headers=headers)
    assert strings.status_code == 200
    assert [row["id"] for row in strings.json()] == [str(string_a.id)]

    foreign_strings = client.get(
        f"{_INVERTERS}/{string_b.id}/strings", headers=headers
    )
    assert foreign_strings.status_code == 404

    other_string = client.get(f"{_STRINGS}/{string_b.id}", headers=headers)
    assert other_string.status_code == 200
    body = other_string.json()
    assert body["id"] == str(string_b.id)
    assert body["inverter_id"] == str(inverter_b.id)
    assert body["code"] == "pv-b"
    assert body["monitored"] is True


def test_plant_detail_counts_strings_alerts_and_last_cycle(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(code="plant-main", source_key="fake")
    other = asset_factory.plant(code="plant-other", source_key="other")
    bare = asset_factory.plant(code="plant-bare")
    inverter = asset_factory.inverter(plant)
    other_inverter = asset_factory.inverter(other)
    monitored = asset_factory.string(inverter, monitored=True)
    quiet = asset_factory.string(inverter, monitored=False)
    other_string = asset_factory.string(other_inverter)
    _alert(application_session, monitored.id, "low_current", "open")
    _alert(application_session, quiet.id, "high_current", "acknowledged")
    _alert(application_session, monitored.id, "zero_current", "resolved")
    _alert(application_session, other_string.id, "low_current", "open")
    newer_start = datetime(2026, 1, 15, 10, 10, tzinfo=UTC)
    _cycle(application_session, "fake", datetime(2026, 1, 15, 10, 0, tzinfo=UTC))
    newer = _cycle(application_session, "fake", newer_start)
    _cycle(application_session, "other", datetime(2026, 1, 15, 12, 0, tzinfo=UTC))
    application_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(plant.id)
    assert body["code"] == "plant-main"
    assert body["source_key"] == "fake"
    assert body["string_count"] == 2
    assert body["monitored_count"] == 1
    assert body["open_alert_count"] == 2
    assert body["last_cycle"]["id"] == str(newer.id)
    assert body["last_cycle"]["status"] == "succeeded"
    assert _instant(body["last_cycle"]["window_start"]) == newer_start
    assert _instant(body["last_cycle"]["window_end"]) == newer_start + timedelta(
        minutes=10
    )

    bare_detail = client.get(f"{_PLANTS}/{bare.id}", headers=headers)
    assert bare_detail.status_code == 200
    assert bare_detail.json()["string_count"] == 0
    assert bare_detail.json()["monitored_count"] == 0
    assert bare_detail.json()["open_alert_count"] == 0
    assert bare_detail.json()["last_cycle"] is None
    empty = client.get(f"{_PLANTS}/{bare.id}/inverters", headers=headers)
    assert empty.json() == []


@pytest.mark.parametrize(
    "path",
    [
        f"{_PLANTS}/{_MISSING}",
        f"{_PLANTS}/{_MISSING}/inverters",
        f"{_INVERTERS}/{_MISSING}",
        f"{_INVERTERS}/{_MISSING}/strings",
        f"{_STRINGS}/{_MISSING}",
        f"{_STRINGS}/{_MISSING}/readings",
        f"{_PLANTS}/{_MISSING}/environment",
        f"{_PLANTS}/{_MISSING}/latest",
        f"{_PLANTS}/{_MISSING}/string-snapshot",
        f"{_PLANTS}/{_MISSING}/plant-reading",
        f"{_PLANTS}/{_MISSING}/plant-readings",
    ],
)
def test_unknown_asset_is_not_found(
    client: TestClient, headers: dict[str, str], path: str
) -> None:
    response = client.get(path, params=_RANGE, headers=headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_time_filters_are_half_open_and_ascending(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    application_session.commit()
    included = (_START, datetime(2026, 1, 15, 1, tzinfo=UTC), _UNMATCHED)
    for observed_at in (*included, _END, _START - timedelta(minutes=5)):
        _reading(telemetry_session, solar_string.id, observed_at, 1.0)
        _environment(telemetry_session, plant.id, observed_at, 100.0)
    telemetry_session.commit()
    params = {"from": _START.isoformat(), "to": _END.isoformat()}

    readings = client.get(
        f"{_STRINGS}/{solar_string.id}/readings", params=params, headers=headers
    )
    environment = client.get(
        f"{_PLANTS}/{plant.id}/environment", params=params, headers=headers
    )

    assert readings.status_code == 200
    body = readings.json()
    assert [_instant(row["observed_at"]) for row in body["items"]] == list(
        included
    )
    assert body["total"] == 3
    assert body["limit"] == 3
    assert body["offset"] == 0
    assert body["items"][0]["expected_current_a"] is None
    assert body["items"][0]["deviation_ratio"] is None
    assert environment.status_code == 200
    env = environment.json()
    assert [_instant(row["observed_at"]) for row in env["items"]] == list(included)
    assert env["total"] == 3
    assert env["items"][0]["irradiance_w_m2"] == 100.0
    assert env["items"][0]["ambient_temp_c"] == 31.0


def test_range_longer_than_seven_days_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    application_session.commit()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    exact = {"from": start.isoformat(), "to": (start + timedelta(days=7)).isoformat()}
    longer = {
        "from": start.isoformat(),
        "to": (start + timedelta(days=7, seconds=1)).isoformat(),
    }
    paths = (
        f"{_STRINGS}/{solar_string.id}/readings",
        f"{_PLANTS}/{plant.id}/environment",
        f"{_PLANTS}/{plant.id}/plant-readings",
    )

    for path in paths:
        rejected = client.get(path, params=longer, headers=headers)
        assert rejected.status_code == 400
        assert rejected.json()["error"]["code"] == "validation_error"
        assert rejected.json()["error"]["message"] == "range longer than 7 days"
        allowed = client.get(path, params=exact, headers=headers)
        assert allowed.status_code == 200
        assert allowed.json() == {
            "items": [],
            "total": 0,
            "limit": 0,
            "offset": 0,
        }


def test_naive_from_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    application_session.commit()

    response = client.get(
        f"{_STRINGS}/{solar_string.id}/readings",
        params={"from": "2026-01-15T00:00:00", "to": _END.isoformat()},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_expected_current_follows_the_baseline_cell(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    _baseline_cell(
        application_session, solar_string.id, _MATCHED, plant.timezone
    )
    application_session.commit()
    _reading(telemetry_session, solar_string.id, _MATCHED, 4.0, voltage_v=610.0)
    _reading(
        telemetry_session, solar_string.id, _UNMATCHED, 3.0, voltage_v=None
    )
    _environment(telemetry_session, plant.id, _MATCHED, _IRRADIANCE)
    telemetry_session.commit()

    response = client.get(
        f"{_STRINGS}/{solar_string.id}/readings",
        params={"from": _START.isoformat(), "to": _END.isoformat()},
        headers=headers,
    )

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 2
    matched, unmatched = items
    assert _instant(matched["observed_at"]) == _MATCHED
    assert matched["current_a"] == 4.0
    assert matched["voltage_v"] == 610.0
    assert matched["expected_current_a"] == _EXPECTED_A
    assert matched["deviation_ratio"] == 0.5
    assert _instant(unmatched["observed_at"]) == _UNMATCHED
    assert unmatched["voltage_v"] is None
    assert unmatched["expected_current_a"] is None
    assert unmatched["deviation_ratio"] is None


def test_readings_use_the_app_settings(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    _baseline_cell(
        application_session, solar_string.id, _MATCHED, plant.timezone
    )
    application_session.commit()
    _reading(telemetry_session, solar_string.id, _MATCHED, 4.0)
    _environment(telemetry_session, plant.id, _MATCHED, _IRRADIANCE)
    telemetry_session.commit()
    settings = client.app.state.settings
    settings.baseline_min_samples = get_settings().baseline_min_samples + 1

    response = client.get(
        f"{_STRINGS}/{solar_string.id}/readings",
        params={"from": _START.isoformat(), "to": _END.isoformat()},
        headers=headers,
    )

    assert response.status_code == 200
    (item,) = response.json()["items"]
    assert item["expected_current_a"] is None
    assert item["deviation_ratio"] is None


def test_latest_returns_one_row_per_string(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    other = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    string_a = asset_factory.string(inverter, code="pv-a")
    string_b = asset_factory.string(inverter, code="pv-b")
    other_string = asset_factory.string(asset_factory.inverter(other))
    later = _MATCHED + timedelta(minutes=10)
    _baseline_cell(application_session, string_a.id, later, plant.timezone)
    application_session.commit()
    _reading(telemetry_session, string_a.id, _MATCHED, 1.0)
    _reading(telemetry_session, string_a.id, later, 4.0)
    _reading(telemetry_session, string_b.id, _UNMATCHED, 3.0, voltage_v=None)
    _reading(telemetry_session, other_string.id, later, 9.0)
    _environment(telemetry_session, plant.id, later, _IRRADIANCE)
    telemetry_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/latest", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert [row["string_id"] for row in body["items"]] == [
        str(string_a.id),
        str(string_b.id),
    ]
    first, second = body["items"]
    assert _instant(first["observed_at"]) == later
    assert first["current_a"] == 4.0
    assert first["expected_current_a"] == _EXPECTED_A
    assert first["deviation_ratio"] == 0.5
    assert _instant(second["observed_at"]) == _UNMATCHED
    assert second["current_a"] == 3.0
    assert second["expected_current_a"] is None
    assert second["deviation_ratio"] is None
    assert str(other_string.id) not in {row["string_id"] for row in body["items"]}


def _plant_reading(
    session: Session,
    plant_id: uuid.UUID,
    observed_at: datetime,
    active_power_kw: float,
) -> None:
    session.add(
        PlantReading(
            plant_id=plant_id,
            observed_at=observed_at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            active_power_kw=active_power_kw,
            daily_yield_kwh=12.5,
            total_yield_kwh=400.0,
        )
    )


def test_plant_reading_is_null_when_none_is_stored(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    application_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/plant-reading", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "observed_at": None,
        "active_power_kw": None,
        "daily_yield_kwh": None,
        "total_yield_kwh": None,
    }


def test_plant_reading_returns_the_latest_row(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    application_session.commit()
    later = _MATCHED + timedelta(minutes=10)
    _plant_reading(telemetry_session, plant.id, _MATCHED, 10.0)
    _plant_reading(telemetry_session, plant.id, later, 22.5)
    _plant_reading(telemetry_session, other.id, later + timedelta(minutes=10), 99.0)
    telemetry_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/plant-reading", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert _instant(body["observed_at"]) == later
    assert body["active_power_kw"] == 22.5
    assert body["daily_yield_kwh"] == 12.5
    assert body["total_yield_kwh"] == 400.0


def test_plant_readings_are_half_open_and_ascending(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    application_session.commit()
    included = (_START, datetime(2026, 1, 15, 1, tzinfo=UTC), _UNMATCHED)
    for observed_at in (*included, _END, _START - timedelta(minutes=5)):
        _plant_reading(telemetry_session, plant.id, observed_at, 1.0)
    _plant_reading(telemetry_session, other.id, _MATCHED, 99.0)
    telemetry_session.commit()

    response = client.get(
        f"{_PLANTS}/{plant.id}/plant-readings",
        params={"from": _START.isoformat(), "to": _END.isoformat()},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert [_instant(row["observed_at"]) for row in body["items"]] == list(included)
    assert body["total"] == 3
    assert body["limit"] == 3
    assert body["offset"] == 0
    assert body["items"][0]["active_power_kw"] == 1.0
    assert body["items"][0]["daily_yield_kwh"] == 12.5
    assert body["items"][0]["total_yield_kwh"] == 400.0


def _plant_yield(
    session: Session,
    plant_id: uuid.UUID,
    observed_at: datetime,
    daily_yield_kwh: float | None,
) -> None:
    session.add(
        PlantReading(
            plant_id=plant_id,
            observed_at=observed_at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            active_power_kw=1.0,
            daily_yield_kwh=daily_yield_kwh,
            total_yield_kwh=400.0,
        )
    )


def test_daily_yield_takes_the_largest_value_per_plant_local_day(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    application_session.commit()
    # Asia/Colombo is UTC+05:30. 2026-01-14T19:00Z is 15 January 00:30 local,
    # so it belongs to the 15th even though its UTC date is the 14th.
    rows = (
        (datetime(2026, 1, 14, 18, 0, tzinfo=UTC), 900.0),  # 14 Jan 23:30 local
        (datetime(2026, 1, 14, 19, 0, tzinfo=UTC), 0.0),  # 15 Jan 00:30 local
        (datetime(2026, 1, 15, 6, 0, tzinfo=UTC), 120.5),
        (datetime(2026, 1, 15, 12, 0, tzinfo=UTC), 250.0),
        (datetime(2026, 1, 15, 13, 0, tzinfo=UTC), None),
        (datetime(2026, 1, 16, 6, 0, tzinfo=UTC), 75.0),
        (datetime(2026, 1, 17, 6, 0, tzinfo=UTC), 999.0),  # outside [from, to)
    )
    for observed_at, value in rows:
        _plant_yield(telemetry_session, plant.id, observed_at, value)
    _plant_yield(telemetry_session, other.id, datetime(2026, 1, 15, 6, tzinfo=UTC), 5000.0)
    telemetry_session.commit()

    response = client.get(
        f"{_PLANTS}/{plant.id}/daily-yield",
        params={"from": "2026-01-14", "to": "2026-01-17"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == [
        {"date": "2026-01-14", "yield_kwh": 900.0},
        {"date": "2026-01-15", "yield_kwh": 250.0},
        {"date": "2026-01-16", "yield_kwh": 75.0},
    ]
    assert body["total"] == 3


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-01-15", "to": "2026-01-15"},
        {"from": "2026-01-16", "to": "2026-01-15"},
        {"from": "2025-01-01", "to": "2026-01-03"},
    ],
)
def test_daily_yield_rejects_an_empty_or_too_long_range(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
    params: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    application_session.commit()

    response = client.get(
        f"{_PLANTS}/{plant.id}/daily-yield", params=params, headers=headers
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_daily_yield_accepts_a_full_year(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    application_session.commit()

    response = client.get(
        f"{_PLANTS}/{plant.id}/daily-yield",
        params={"from": "2026-01-01", "to": "2027-01-01"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_daily_yield_needs_a_token_and_a_known_plant(
    client: TestClient, headers: dict[str, str]
) -> None:
    params = {"from": "2026-01-15", "to": "2026-01-16"}
    path = f"{_PLANTS}/{_MISSING}/daily-yield"

    assert client.get(path, params=params).status_code == 401
    missing = client.get(path, params=params, headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
