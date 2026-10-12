import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.application.alert import Alert
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.telemetry import BaselineSample, TelemetryRepository
from app.services.baseline.builder import select_samples
from tests.conftest import AssetFactory

_T = datetime(2026, 9, 10, 6, 0, tzinfo=UTC)
_START = _T - timedelta(hours=1)
_END = _T + timedelta(hours=1)
_MIN_IRRADIANCE = 50.0
_TOLERANCE = timedelta(minutes=10)


@dataclass
class _Plant:
    plant: Plant
    inverter: Inverter
    other_inverter: Inverter
    first: SolarString
    sibling: SolarString
    on_other_inverter: SolarString
    unmonitored: SolarString


@pytest.fixture
def site(asset_factory: AssetFactory) -> _Plant:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    other_inverter = asset_factory.inverter(plant)
    return _Plant(
        plant=plant,
        inverter=inverter,
        other_inverter=other_inverter,
        first=asset_factory.string(inverter),
        sibling=asset_factory.string(inverter),
        on_other_inverter=asset_factory.string(other_inverter),
        unmonitored=asset_factory.string(inverter, monitored=False),
    )


def _string(
    session: Session, solar_string: SolarString, at: datetime, current_a: float = 5.0
) -> None:
    session.add(
        StringReading(
            string_id=solar_string.id,
            observed_at=at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            source_record_id=f"{solar_string.code}-{at.isoformat()}",
            current_a=current_a,
            voltage_v=600.0,
            quality="ok",
        )
    )
    session.flush()


def _inverter(
    session: Session, inverter: Inverter, at: datetime, status: str = "producing"
) -> None:
    session.add(
        InverterReading(
            inverter_id=inverter.id,
            observed_at=at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            active_power_kw=20.0,
            status_text="Grid connected",
            status_norm=status,
        )
    )
    session.flush()


def _environment(
    session: Session, plant: Plant, at: datetime, irradiance: float | None
) -> None:
    session.add(
        EnvironmentReading(
            plant_id=plant.id,
            observed_at=at,
            ingestion_cycle_id=uuid.uuid4(),
            source_key="mock",
            irradiance_w_m2=irradiance,
        )
    )
    session.flush()


def _producing(
    session: Session, site: _Plant, at: datetime, irradiance: float = 600.0
) -> None:
    _inverter(session, site.inverter, at)
    _inverter(session, site.other_inverter, at)
    _environment(session, site.plant, at, irradiance)


def _alert(
    string_id: uuid.UUID,
    first_detected_at: datetime,
    *,
    status: str = "open",
    recovered_at: datetime | None = None,
    resolved_at: datetime | None = None,
    fingerprint: str = "low_current",
) -> Alert:
    return Alert(
        string_id=string_id,
        fingerprint=fingerprint,
        status=status,
        severity="medium",
        first_detected_at=first_detected_at,
        confirmed_at=first_detected_at + timedelta(minutes=10),
        last_seen_at=first_detected_at + timedelta(minutes=10),
        recovered_at=recovered_at,
        resolved_at=resolved_at,
    )


def _samples(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> list[BaselineSample]:
    return select_samples(
        AssetRepository(application_session),
        AlertRepository(application_session),
        TelemetryRepository(telemetry_session),
        site.plant.id,
        _START,
        _END,
        min_irradiance=_MIN_IRRADIANCE,
        env_tolerance=_TOLERANCE,
    )


def _keys(samples: list[BaselineSample]) -> set[tuple[uuid.UUID, datetime]]:
    return {(sample.string_id, sample.observed_at) for sample in samples}


def test_monitored_producing_reading_is_a_sample(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    site: _Plant,
) -> None:
    _producing(telemetry_session, site, _T, irradiance=640.0)
    _string(telemetry_session, site.first, _T, current_a=7.25)
    _string(telemetry_session, site.on_other_inverter, _T)
    _string(telemetry_session, site.unmonitored, _T)
    _string(telemetry_session, asset_factory.string(), _T)

    samples = _samples(application_session, telemetry_session, site)

    assert BaselineSample(site.first.id, _T, 7.25, 640.0) in samples
    assert _keys(samples) == {
        (site.first.id, _T),
        (site.on_other_inverter.id, _T),
    }


def test_window_is_inclusive_at_both_ends(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    times = [
        _START - timedelta(minutes=5),
        _START,
        _END,
        _END + timedelta(minutes=5),
    ]
    for at in times:
        _producing(telemetry_session, site, at)
        _string(telemetry_session, site.first, at)

    samples = _samples(application_session, telemetry_session, site)

    assert [sample.observed_at for sample in samples] == [_START, _END]


def test_irradiance_below_the_minimum_is_excluded(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    below = _T
    at_minimum = _T + timedelta(minutes=30)
    _producing(telemetry_session, site, below, irradiance=49.9)
    _producing(telemetry_session, site, at_minimum, irradiance=_MIN_IRRADIANCE)
    _string(telemetry_session, site.first, below)
    _string(telemetry_session, site.first, at_minimum)

    samples = _samples(application_session, telemetry_session, site)

    assert [sample.observed_at for sample in samples] == [at_minimum]


def test_no_environment_within_tolerance_excludes_the_reading(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    site: _Plant,
) -> None:
    too_far = _T
    null_irradiance = _T + timedelta(minutes=40)
    _inverter(telemetry_session, site.inverter, too_far)
    _environment(telemetry_session, site.plant, too_far + timedelta(minutes=11), 600)
    _inverter(telemetry_session, site.inverter, null_irradiance)
    _environment(telemetry_session, site.plant, null_irradiance, None)
    other_plant = asset_factory.plant()
    _environment(telemetry_session, other_plant, too_far, 600.0)
    _string(telemetry_session, site.first, too_far)
    _string(telemetry_session, site.first, null_irradiance)

    assert _samples(application_session, telemetry_session, site) == []


def test_nearest_environment_row_is_used(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    _inverter(telemetry_session, site.inverter, _T)
    _environment(telemetry_session, site.plant, _T, None)
    _environment(telemetry_session, site.plant, _T - timedelta(minutes=8), 300.0)
    _environment(telemetry_session, site.plant, _T + timedelta(minutes=3), 700.0)
    _string(telemetry_session, site.first, _T)

    samples = _samples(application_session, telemetry_session, site)

    assert [sample.irradiance_w_m2 for sample in samples] == [700.0]


def test_nearest_environment_below_minimum_is_not_skipped(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    _inverter(telemetry_session, site.inverter, _T)
    _environment(telemetry_session, site.plant, _T + timedelta(minutes=2), 20.0)
    _environment(telemetry_session, site.plant, _T + timedelta(minutes=9), 400.0)
    _string(telemetry_session, site.first, _T)

    assert _samples(application_session, telemetry_session, site) == []


def test_inverter_not_producing_or_missing_excludes_the_reading(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    standby = _T
    missing = _T + timedelta(minutes=10)
    producing = _T + timedelta(minutes=20)
    for at in (standby, missing, producing):
        _environment(telemetry_session, site.plant, at, 600.0)
        _string(telemetry_session, site.first, at)
    _inverter(telemetry_session, site.inverter, standby, status="standby")
    _inverter(telemetry_session, site.other_inverter, missing)
    _inverter(telemetry_session, site.inverter, producing)

    samples = _samples(application_session, telemetry_session, site)

    assert [sample.observed_at for sample in samples] == [producing]


def test_alert_excludes_only_its_own_string_inside_its_interval(
    application_session: Session, telemetry_session: Session, site: _Plant
) -> None:
    times = [_T + timedelta(minutes=10 * step) for step in range(-1, 4)]
    for at in times:
        _producing(telemetry_session, site, at)
        for solar_string in (site.first, site.sibling, site.on_other_inverter):
            _string(telemetry_session, solar_string, at)
    alerts = AlertRepository(application_session)
    alerts.add(
        _alert(
            site.first.id,
            _T,
            status="resolved",
            recovered_at=_T + timedelta(minutes=20),
            resolved_at=_T + timedelta(minutes=30),
        )
    )
    alerts.add(_alert(site.on_other_inverter.id, _T + timedelta(minutes=10)))

    samples = _samples(application_session, telemetry_session, site)

    by_string: dict[uuid.UUID, list[datetime]] = {}
    for sample in samples:
        by_string.setdefault(sample.string_id, []).append(sample.observed_at)
    assert by_string[site.first.id] == [times[0], times[3], times[4]]
    assert by_string[site.sibling.id] == times
    assert by_string[site.on_other_inverter.id] == times[:2]


def test_exclusion_intervals_end_at_the_earlier_of_resolved_and_recovered(
    application_session: Session, site: _Plant
) -> None:
    repo = AlertRepository(application_session)
    first, sibling, other = site.first.id, site.sibling.id, site.on_other_inverter.id
    repo.add(
        _alert(
            first,
            _T,
            status="resolved",
            recovered_at=_T + timedelta(minutes=40),
            resolved_at=_T + timedelta(minutes=20),
        )
    )
    repo.add(
        _alert(
            first,
            _T + timedelta(minutes=30),
            recovered_at=_T + timedelta(minutes=50),
            fingerprint="zero_current",
        )
    )
    repo.add(_alert(sibling, _T))
    repo.add(_alert(other, _T))
    repo.add(
        _alert(
            first,
            _START - timedelta(hours=2),
            status="resolved",
            resolved_at=_START,
        )
    )
    repo.add(_alert(first, _END + timedelta(minutes=1), fingerprint="high_current"))

    intervals = repo.exclusion_intervals([first, sibling], _START, _END)

    assert len(intervals) == 3
    assert set(intervals) == {
        (first, _T, _T + timedelta(minutes=20)),
        (first, _T + timedelta(minutes=30), _T + timedelta(minutes=50)),
        (sibling, _T, None),
    }
    assert repo.exclusion_intervals([], _START, _END) == []
