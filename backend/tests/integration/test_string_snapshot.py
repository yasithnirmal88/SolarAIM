"""Heatmap snapshot: live values, the last daylight cycle, or nothing."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application.baseline import BaselineProfile
from app.models.telemetry.readings import EnvironmentReading, StringReading
from app.services.baseline.buckets import irradiance_bucket, local_hour, local_month
from app.services.ingestion.readings import ReadingService
from tests.conftest import AssetFactory

# 11:00 and 19:30 Asia/Colombo.
_NOON = datetime(2026, 1, 15, 5, 30, tzinfo=UTC)
_NIGHT = datetime(2026, 1, 15, 14, 0, tzinfo=UTC)
_IRRADIANCE = 850.0


def _service(application: Session, telemetry: Session) -> ReadingService:
    return ReadingService(application, telemetry, get_settings())


def _reading(session: Session, string_id: uuid.UUID, at: datetime, current: float) -> None:
    session.add(
        StringReading(
            string_id=string_id,
            observed_at=at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            current_a=current,
            voltage_v=600.0,
            quality="ok",
        )
    )


def _environment(session: Session, plant_id: uuid.UUID, at: datetime, irradiance: float) -> None:
    session.add(
        EnvironmentReading(
            plant_id=plant_id,
            observed_at=at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            irradiance_w_m2=irradiance,
        )
    )


def _cell(session: Session, string_id: uuid.UUID, at: datetime, timezone: str) -> None:
    settings = get_settings()
    session.add(
        BaselineProfile(
            string_id=string_id,
            irradiance_bucket=irradiance_bucket(
                _IRRADIANCE, settings.baseline_irradiance_bucket_w_m2
            ),
            hour_of_day_local=local_hour(at, timezone),
            month=local_month(at, timezone),
            version=1,
            expected_current_a=8.0,
            p10_current_a=7.0,
            p90_current_a=9.0,
            sample_count=settings.baseline_min_samples,
            built_from_start=at - timedelta(days=30),
            built_from_end=at,
            built_at=at,
            effective=True,
        )
    )


def test_live_when_the_latest_reading_has_a_ratio(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    string = asset_factory.string(asset_factory.inverter(plant))
    _cell(application_session, string.id, _NOON, plant.timezone)
    application_session.commit()
    _reading(telemetry_session, string.id, _NOON, 4.0)
    _environment(telemetry_session, plant.id, _NOON, _IRRADIANCE)
    telemetry_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "live"
    assert snapshot.reason is None
    assert snapshot.as_of == _NOON
    assert [point.deviation_ratio for point in snapshot.items] == [0.5]


def test_night_falls_back_to_the_last_daylight_cycle(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    inverter = asset_factory.inverter(plant)
    string_a = asset_factory.string(inverter, code="pv-a")
    string_b = asset_factory.string(inverter, code="pv-b")
    _cell(application_session, string_a.id, _NOON, plant.timezone)
    application_session.commit()
    earlier = _NOON - timedelta(minutes=10)
    for string_id in (string_a.id, string_b.id):
        _reading(telemetry_session, string_id, earlier, 8.0)
        _reading(telemetry_session, string_id, _NOON, 6.0)
        _reading(telemetry_session, string_id, _NIGHT, 0.0)
    _environment(telemetry_session, plant.id, earlier, _IRRADIANCE)
    _environment(telemetry_session, plant.id, _NOON, _IRRADIANCE)
    _environment(telemetry_session, plant.id, _NIGHT, 0.0)
    telemetry_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "last_daylight"
    assert snapshot.reason == "outside_daylight"
    assert snapshot.as_of == _NOON
    assert snapshot.latest_observed_at == _NIGHT
    assert snapshot.latest_irradiance_w_m2 == 0.0
    by_string = {point.string_id: point for point in snapshot.items}
    assert by_string[string_a.id].deviation_ratio == 0.75
    assert by_string[string_a.id].observed_at == _NOON
    # pv-b has no own cell; the inverter-level fallback still judges it.
    assert by_string[string_b.id].deviation_ratio == 0.75
    assert set(by_string) == {string_a.id, string_b.id}


def test_daylight_without_a_cell_for_the_hour_says_so(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    string = asset_factory.string(asset_factory.inverter(plant))
    _cell(application_session, string.id, _NOON, plant.timezone)
    application_session.commit()
    later = _NOON + timedelta(hours=2)
    _reading(telemetry_session, string.id, _NOON, 8.0)
    _reading(telemetry_session, string.id, later, 8.0)
    _environment(telemetry_session, plant.id, _NOON, _IRRADIANCE)
    _environment(telemetry_session, plant.id, later, _IRRADIANCE)
    telemetry_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "last_daylight"
    assert snapshot.reason == "no_baseline_for_hour"
    assert snapshot.as_of == _NOON


def test_no_daylight_cycle_with_coverage_is_an_honest_empty_state(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    string = asset_factory.string(asset_factory.inverter(plant))
    application_session.commit()
    _reading(telemetry_session, string.id, _NOON, 8.0)
    _reading(telemetry_session, string.id, _NIGHT, 0.0)
    _environment(telemetry_session, plant.id, _NOON, _IRRADIANCE)
    _environment(telemetry_session, plant.id, _NIGHT, 0.0)
    telemetry_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "none"
    assert snapshot.reason == "outside_daylight"
    assert snapshot.items == []
    assert snapshot.latest_observed_at == _NIGHT


def test_daylight_older_than_seven_days_is_not_shown(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant(timezone="Asia/Colombo")
    string = asset_factory.string(asset_factory.inverter(plant))
    _cell(application_session, string.id, _NOON, plant.timezone)
    application_session.commit()
    much_later = _NIGHT + timedelta(days=8)
    _reading(telemetry_session, string.id, _NOON, 8.0)
    _reading(telemetry_session, string.id, much_later, 0.0)
    _environment(telemetry_session, plant.id, _NOON, _IRRADIANCE)
    _environment(telemetry_session, plant.id, much_later, 0.0)
    telemetry_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "none"


def test_a_plant_without_readings_is_none(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    application_session.commit()

    snapshot = _service(application_session, telemetry_session).snapshot(plant.id)

    assert snapshot.state == "none"
    assert snapshot.reason is None
    assert snapshot.items == []
