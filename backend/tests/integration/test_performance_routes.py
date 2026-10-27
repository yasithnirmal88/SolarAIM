"""Daily PR, string energy lost, LKR, and the CSV/PDF exports."""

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
from app.models.application.baseline import BaselineProfile
from app.models.application.user import User
from app.models.telemetry.readings import EnvironmentReading, PlantReading, StringReading
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from app.services.baseline.buckets import irradiance_bucket, local_hour, local_month
from tests.accounts import assign_role
from tests.conftest import AssetFactory

# 10:00, 10:05 and 10:10 Asia/Colombo on 2026-01-15.
_TIMES = [datetime(2026, 1, 15, 4, 30, tzinfo=UTC) + timedelta(minutes=5 * i) for i in range(3)]
_IRRADIANCE = 1000.0
_RANGE = {"from": "2026-01-15", "to": "2026-01-17"}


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
        "/api/v1/auth/login", json={"username": MASTER_USERNAME, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _plant_with_data(
    application: Session, telemetry: Session, factory: AssetFactory
) -> uuid.UUID:
    settings = get_settings()
    plant = factory.plant(timezone="Asia/Colombo")
    inverter = factory.inverter(plant, code="inv-1")
    healthy = factory.string(inverter, code="pv-a")
    weak = factory.string(inverter, code="pv-b")
    application.add(
        BaselineProfile(
            string_id=healthy.id,
            irradiance_bucket=irradiance_bucket(
                _IRRADIANCE, settings.baseline_irradiance_bucket_w_m2
            ),
            hour_of_day_local=local_hour(_TIMES[0], plant.timezone),
            month=local_month(_TIMES[0], plant.timezone),
            version=1,
            expected_current_a=8.0,
            p10_current_a=7.0,
            p90_current_a=9.0,
            sample_count=settings.baseline_min_samples,
            built_from_start=_TIMES[0] - timedelta(days=30),
            built_from_end=_TIMES[0],
            built_at=_TIMES[0],
            effective=True,
        )
    )
    application.commit()
    for index, at in enumerate(_TIMES):
        for string_id, current, voltage in (
            (healthy.id, 8.0, 600.0),
            # The last weak reading has no voltage: the sibling median is used.
            (weak.id, 2.0, None if index == 2 else 600.0),
        ):
            telemetry.add(
                StringReading(
                    string_id=string_id,
                    observed_at=at,
                    ingestion_cycle_id=uuid.uuid4(),
                    source_key="fake",
                    current_a=current,
                    voltage_v=voltage,
                    quality="ok",
                )
            )
        telemetry.add(
            EnvironmentReading(
                plant_id=plant.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="fake",
                irradiance_w_m2=_IRRADIANCE,
            )
        )
        telemetry.add(
            PlantReading(
                plant_id=plant.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="fake",
                active_power_kw=100.0,
                daily_yield_kwh=40.0 + 5 * index,
                total_yield_kwh=400.0,
            )
        )
    telemetry.commit()
    return plant.id


def _put(client: TestClient, headers: dict[str, str], key: str, value: object) -> int:
    response = client.put(
        f"/api/v1/configuration/economics/{key}", json={"value": value}, headers=headers
    )
    return response.status_code


def test_without_tariff_or_capacity_nothing_is_invented(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant_id = _plant_with_data(application_session, telemetry_session, asset_factory)

    response = client.get(f"/api/v1/plants/{plant_id}/performance", params=_RANGE, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["tariff_lkr_per_kwh"] is None
    assert body["dc_capacity_kwp"] is None
    first, second = body["days"]
    assert first["date"] == "2026-01-15"
    assert first["yield_kwh"] == 50.0
    assert first["insolation_kwh_m2"] == pytest.approx(1 / 6)
    assert first["pr"] is None
    assert first["pr_note"] == "capacity_unset"
    assert first["lost_kwh"] == pytest.approx(0.9)
    assert first["expected_kwh"] == pytest.approx(2.4)
    assert first["lost_lkr"] is None
    assert first["judged_readings"] == 6
    [loss] = first["strings"]
    assert loss["string_code"] == "pv-b"
    assert loss["inverter_code"] == "inv-1"
    assert loss["lost_kwh"] == pytest.approx(0.9)
    assert loss["low_minutes"] == pytest.approx(15.0)
    assert loss["worst_ratio"] == pytest.approx(0.25)
    assert loss["lost_lkr"] is None
    assert second["date"] == "2026-01-16"
    assert second["loss_note"] == "no_string_readings"
    assert second["lost_kwh"] is None
    assert second["yield_kwh"] is None


def test_with_tariff_and_capacity(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant_id = _plant_with_data(application_session, telemetry_session, asset_factory)
    assert _put(client, headers, "tariff_lkr_per_kwh", 50) == 200
    assert _put(client, headers, "dc_capacity_kwp", 1000) == 200

    body = client.get(
        f"/api/v1/plants/{plant_id}/performance", params=_RANGE, headers=headers
    ).json()

    first = body["days"][0]
    assert body["tariff_lkr_per_kwh"] == 50.0
    assert first["pr"] == pytest.approx(50 / (1000 * (1 / 6)))
    assert first["pr_note"] is None
    assert first["lost_lkr"] == pytest.approx(45.0)
    assert first["strings"][0]["lost_lkr"] == pytest.approx(45.0)
    assert body["days"][1]["pr_note"] == "no_yield"


def test_no_baseline_says_expected_cannot_be_computed(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant_id = _plant_with_data(application_session, telemetry_session, asset_factory)
    application_session.query(BaselineProfile).delete()
    application_session.commit()

    first = client.get(
        f"/api/v1/plants/{plant_id}/performance", params=_RANGE, headers=headers
    ).json()["days"][0]

    assert first["loss_note"] == "no_baseline"
    assert first["lost_kwh"] is None
    assert first["expected_kwh"] is None
    assert first["strings"] == []


def test_economics_values_are_validated_and_clearable(
    client: TestClient, headers: dict[str, str]
) -> None:
    category = client.get("/api/v1/configuration/economics", headers=headers).json()
    assert {item["key"]: item["value"] for item in category["items"]} == {
        "tariff_lkr_per_kwh": None,
        "dc_capacity_kwp": None,
    }
    assert _put(client, headers, "tariff_lkr_per_kwh", -1) == 400
    assert _put(client, headers, "tariff_lkr_per_kwh", "abc") == 400
    assert _put(client, headers, "dc_capacity_kwp", True) == 400
    assert _put(client, headers, "tariff_lkr_per_kwh", 42.5) == 200
    assert _put(client, headers, "tariff_lkr_per_kwh", None) == 200
    category = client.get("/api/v1/configuration/economics", headers=headers).json()
    assert category["items"][0] == {"key": "tariff_lkr_per_kwh", "value": None}


def test_range_is_bounded(
    client: TestClient,
    headers: dict[str, str],
    asset_factory: AssetFactory,
    application_session: Session,
) -> None:
    plant = asset_factory.plant()
    application_session.commit()
    url = f"/api/v1/plants/{plant.id}/performance"
    assert client.get(url, params={"from": "2026-01-01", "to": "2026-03-01"}, headers=headers).status_code == 400
    assert client.get(url, params={"from": "2026-01-02", "to": "2026-01-02"}, headers=headers).status_code == 400
    missing = f"/api/v1/plants/{uuid.uuid4()}/performance"
    assert client.get(missing, params=_RANGE, headers=headers).status_code == 404
    assert client.get(url, params=_RANGE).status_code == 401


def test_csv_and_pdf_exports(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant_id = _plant_with_data(application_session, telemetry_session, asset_factory)
    assert _put(client, headers, "tariff_lkr_per_kwh", 50) == 200

    csv_response = client.get(
        f"/api/v1/plants/{plant_id}/performance/report.csv", params=_RANGE, headers=headers
    )
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "solaraim-performance-2026-01-15-2026-01-17.csv" in csv_response.headers["content-disposition"]
    lines = csv_response.text.splitlines()
    assert lines[0].startswith("date,scope,inverter,string,yield_kwh")
    assert lines[1].startswith("2026-01-15,plant,,,50.0,0.167,,2.4,0.90,45,")
    assert "DC capacity not set in Settings" in lines[1]
    assert lines[2] == "2026-01-15,string,inv-1,pv-b,,,,,0.90,45,15,0.25,"
    assert lines[3].startswith("2026-01-16,plant,")

    pdf_response = client.get(
        f"/api/v1/plants/{plant_id}/performance/report.pdf", params=_RANGE, headers=headers
    )
    assert pdf_response.status_code == 200
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert pdf_response.content.startswith(b"%PDF-1.4")
    assert pdf_response.content.rstrip().endswith(b"%%EOF")
