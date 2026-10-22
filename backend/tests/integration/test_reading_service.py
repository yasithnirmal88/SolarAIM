import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.models.telemetry.readings import PlantReading
from app.repositories.telemetry import TelemetryRepository
from app.services.ingestion.readings import PlantReadingPoint, ReadingService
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
