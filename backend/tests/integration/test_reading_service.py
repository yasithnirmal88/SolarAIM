import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationError
from app.models.telemetry.readings import PlantReading
from app.repositories.telemetry import TelemetryRepository
from app.services.ingestion.readings import (
    PlantHistoryPoint,
    PlantReadingPoint,
    ReadingService,
)
from tests.conftest import AssetFactory

_START = datetime(2026, 1, 15, 5, 30, tzinfo=UTC)


def _service(
    application_session: Session, telemetry_session: Session
) -> ReadingService:
    return ReadingService(
        application_session, telemetry_session, get_settings()
    )


def test_plant_reading_missing_plant_is_not_found(
    application_session: Session, telemetry_session: Session
) -> None:
    service = _service(application_session, telemetry_session)

    with pytest.raises(NotFoundError, match="does not exist"):
        service.plant_reading(uuid.uuid4())


def test_plant_reading_is_null_when_none_is_stored(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()

    point = _service(application_session, telemetry_session).plant_reading(plant.id)

    assert point == PlantReadingPoint(None, None, None, None)


def test_plant_reading_returns_the_latest_row(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    later = _START + timedelta(minutes=10)
    repo = TelemetryRepository(telemetry_session)
    repo.insert_plant_reading(
        PlantReading(
            plant_id=plant.id,
            observed_at=_START,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            active_power_kw=10.0,
            daily_yield_kwh=1.0,
            total_yield_kwh=100.0,
        )
    )
    repo.insert_plant_reading(
        PlantReading(
            plant_id=plant.id,
            observed_at=later,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            active_power_kw=22.5,
            daily_yield_kwh=4.0,
            total_yield_kwh=122.5,
        )
    )

    point = _service(application_session, telemetry_session).plant_reading(plant.id)

    assert point == PlantReadingPoint(
        observed_at=later,
        active_power_kw=22.5,
        daily_yield_kwh=4.0,
        total_yield_kwh=122.5,
    )


def test_plant_history_missing_plant_is_not_found(
    application_session: Session, telemetry_session: Session
) -> None:
    service = _service(application_session, telemetry_session)
    end = _START + timedelta(hours=1)

    with pytest.raises(NotFoundError, match="does not exist"):
        service.plant_history(uuid.uuid4(), _START, end)


def test_plant_history_is_half_open_and_ascending(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    repo = TelemetryRepository(telemetry_session)
    included = (
        (_START, 1.0),
        (_START + timedelta(minutes=10), 2.5),
        (_START + timedelta(minutes=20), 4.0),
    )
    for observed_at, daily_yield in (
        *included,
        (_START + timedelta(minutes=30), 9.0),
        (_START - timedelta(minutes=10), 0.5),
    ):
        repo.insert_plant_reading(
            PlantReading(
                plant_id=plant.id,
                observed_at=observed_at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="fake",
                active_power_kw=daily_yield,
                daily_yield_kwh=daily_yield,
                total_yield_kwh=100.0 + daily_yield,
            )
        )
    repo.insert_plant_reading(
        PlantReading(
            plant_id=other.id,
            observed_at=_START + timedelta(minutes=10),
            ingestion_cycle_id=uuid.uuid4(),
            source_key="fake",
            active_power_kw=99.0,
            daily_yield_kwh=99.0,
            total_yield_kwh=999.0,
        )
    )

    points = _service(application_session, telemetry_session).plant_history(
        plant.id, _START, _START + timedelta(minutes=30)
    )

    assert points == [
        PlantHistoryPoint(
            observed_at=observed_at,
            active_power_kw=daily_yield,
            daily_yield_kwh=daily_yield,
            total_yield_kwh=100.0 + daily_yield,
        )
        for observed_at, daily_yield in included
    ]


def test_plant_history_rejects_a_range_longer_than_seven_days(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    service = _service(application_session, telemetry_session)

    with pytest.raises(ValidationError, match="range longer than 7 days"):
        service.plant_history(
            plant.id, _START, _START + timedelta(days=7, seconds=1)
        )
