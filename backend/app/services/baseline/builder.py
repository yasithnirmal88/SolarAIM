"""Baseline rebuild from stored telemetry."""

import uuid
from datetime import datetime, timedelta

from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.telemetry import BaselineSample, TelemetryRepository

_PRODUCING = "producing"


def select_samples(
    assets: AssetRepository,
    alerts: AlertRepository,
    telemetry: TelemetryRepository,
    plant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    min_irradiance: float,
    env_tolerance: timedelta,
) -> list[BaselineSample]:
    """Readings of the plant's monitored strings that may feed a baseline."""
    string_inverters = [
        (solar_string.id, inverter.id)
        for inverter in assets.list_inverters(plant_id)
        for solar_string in assets.list_strings(inverter.id)
        if solar_string.monitored
    ]
    exclusions = alerts.exclusion_intervals(
        [string_id for string_id, _ in string_inverters], start, end
    )
    return telemetry.baseline_samples(
        string_inverters,
        plant_id=plant_id,
        start=start,
        end=end,
        min_irradiance=min_irradiance,
        env_tolerance=env_tolerance,
        inverter_status=_PRODUCING,
        exclusions=exclusions,
    )
