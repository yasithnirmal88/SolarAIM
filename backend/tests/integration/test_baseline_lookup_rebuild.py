import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.services.baseline.builder import BaselineBuilder
from app.services.baseline.lookup import BaselineLookup, ExpectedCurrent
from tests.conftest import AssetFactory

# 06:00Z is 11:30 in Asia/Colombo.
_T = datetime(2026, 9, 10, 6, 0, tzinfo=UTC)


def test_lookup_reads_the_effective_cells_written_by_rebuild(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    for step in range(4):
        at = _T + timedelta(minutes=5 * step)
        telemetry_session.add(
            InverterReading(
                inverter_id=inverter.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="mock",
                active_power_kw=20.0,
                status_text="Grid connected",
                status_norm="producing",
            )
        )
        telemetry_session.add(
            EnvironmentReading(
                plant_id=plant.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="mock",
                irradiance_w_m2=650.0,
            )
        )
        telemetry_session.add(
            StringReading(
                string_id=solar_string.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="mock",
                source_record_id=f"{solar_string.id}-{at.isoformat()}",
                current_a=5.0 + step,
                voltage_v=600.0,
                quality="ok",
            )
        )
    telemetry_session.flush()
    values: dict[str, object] = {
        "baseline_min_samples": 3,
        "baseline_window_days": 7,
    }
    settings = Settings(**values)  # type: ignore[arg-type]

    report = BaselineBuilder(
        application_session, telemetry_session, settings
    ).rebuild(plant.id)
    result = BaselineLookup(application_session, plant.id, settings).expected(
        solar_string.id, _T, 650.0
    )

    assert report.version == 1
    assert isinstance(result, ExpectedCurrent)
    assert result.level == "string"
    assert result.confidence == "medium"
    assert result.sample_count == 4
    assert result.version == 1
    assert result.expected_current_a == 6.5
    assert result.p10_current_a == 5.3
    assert result.p90_current_a == 7.7
