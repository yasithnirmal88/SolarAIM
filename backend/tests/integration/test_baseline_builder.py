import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.baseline import BaselineProfile
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.repositories.baselines import BaselineRepository
from app.services.baseline.builder import BaselineBuilder
from tests.conftest import AssetFactory

# 06:00Z is 11:30 in Asia/Colombo.
_T = datetime(2026, 9, 10, 6, 0, tzinfo=UTC)
_MIN_SAMPLES = 3


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "baseline_min_samples": _MIN_SAMPLES,
        "baseline_window_days": 7,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _builder(
    application_session: Session, telemetry_session: Session, **overrides: object
) -> BaselineBuilder:
    return BaselineBuilder(
        application_session, telemetry_session, _settings(**overrides)
    )


def _readings(
    session: Session,
    plant: Plant,
    inverter: Inverter,
    strings: Sequence[tuple[SolarString, int]],
    *,
    start: datetime = _T,
    irradiance: float = 650.0,
) -> None:
    """Producing rows every 5 minutes; each string gets its own count of readings."""
    for step in range(max(count for _, count in strings)):
        at = start + timedelta(minutes=5 * step)
        session.add(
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
        session.add(
            EnvironmentReading(
                plant_id=plant.id,
                observed_at=at,
                ingestion_cycle_id=uuid.uuid4(),
                source_key="mock",
                irradiance_w_m2=irradiance,
            )
        )
        for solar_string, count in strings:
            if step >= count:
                continue
            session.add(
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
    session.flush()


def _profiles(
    session: Session, strings: Sequence[SolarString]
) -> list[BaselineProfile]:
    session.expire_all()
    statement = (
        select(BaselineProfile)
        .where(BaselineProfile.string_id.in_([s.id for s in strings]))
        .order_by(BaselineProfile.version, BaselineProfile.string_id)
    )
    return list(session.scalars(statement).all())


def _versions(session: Session, strings: Sequence[SolarString]) -> dict[int, bool]:
    return {p.version: p.effective for p in _profiles(session, strings)}


def test_first_rebuild_writes_version_one_as_effective(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 4)])
    latest = _T + timedelta(minutes=15)
    _readings(
        telemetry_session,
        plant,
        inverter,
        [(solar_string, 1)],
        start=latest - timedelta(days=7, minutes=5),
    )

    report = _builder(application_session, telemetry_session).rebuild(plant.id)

    assert report.plant_id == plant.id
    assert report.version == 1
    assert report.built_from_end == latest
    assert report.built_from_start == latest - timedelta(days=7)
    assert report.samples_used == 4
    assert report.cells_written == 1
    assert report.strings_with_string_cells == 1
    assert report.strings_insufficient == ()
    [profile] = _profiles(application_session, [solar_string])
    assert profile.effective is True
    assert (profile.irradiance_bucket, profile.hour_of_day_local, profile.month) == (
        600,
        11,
        9,
    )
    assert profile.expected_current_a == pytest.approx(6.5)
    assert profile.p10_current_a == pytest.approx(5.3)
    assert profile.p90_current_a == pytest.approx(7.7)
    assert profile.sample_count == 4
    assert profile.built_from_start == report.built_from_start
    assert profile.built_from_end == latest


def test_window_days_argument_overrides_the_setting(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 1)])
    _readings(
        telemetry_session,
        plant,
        inverter,
        [(solar_string, 1)],
        start=_T + timedelta(days=2),
    )

    report = _builder(application_session, telemetry_session).rebuild(
        plant.id, window_days=1
    )

    assert report.built_from_start == _T + timedelta(days=1)
    assert report.samples_used == 1


def test_second_rebuild_switches_the_effective_version(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 3)])
    builder = _builder(application_session, telemetry_session)

    builder.rebuild(plant.id)
    report = builder.rebuild(plant.id)

    assert report.version == 2
    assert _versions(application_session, [solar_string]) == {1: False, 2: True}


def test_only_the_newest_three_versions_are_kept(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 3)])
    builder = _builder(application_session, telemetry_session)

    for _ in range(4):
        builder.rebuild(plant.id)

    assert _versions(application_session, [solar_string]) == {
        2: False,
        3: False,
        4: True,
    }


def test_failed_rebuild_leaves_the_previous_version_effective(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 3)])
    builder = _builder(application_session, telemetry_session)
    builder.rebuild(plant.id)

    def fail(*_: object) -> None:
        raise RuntimeError("write failed")

    monkeypatch.setattr(BaselineRepository, "set_effective_version", fail)
    with pytest.raises(RuntimeError, match="write failed"):
        builder.rebuild(plant.id)

    assert _versions(application_session, [solar_string]) == {1: True}


def test_no_readings_writes_nothing(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))

    report = _builder(application_session, telemetry_session).rebuild(plant.id)

    assert report.version is None
    assert report.built_from_start is None
    assert report.built_from_end is None
    assert report.samples_used == 0
    assert report.cells_written == 0
    assert report.strings_insufficient == (solar_string.code,)
    assert _profiles(application_session, [solar_string]) == []


def test_another_plants_cells_are_untouched(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    other_plant = asset_factory.plant()
    other_inverter = asset_factory.inverter(other_plant)
    other_string = asset_factory.string(other_inverter)
    _readings(telemetry_session, plant, inverter, [(solar_string, 3)])
    _readings(telemetry_session, other_plant, other_inverter, [(other_string, 3)])
    builder = _builder(application_session, telemetry_session)

    assert builder.rebuild(other_plant.id).version == 1
    for _ in range(4):
        builder.rebuild(plant.id)

    assert _versions(application_session, [other_string]) == {1: True}
    assert _versions(application_session, [solar_string]) == {
        2: False,
        3: False,
        4: True,
    }


def test_strings_insufficient_lists_strings_with_too_few_samples(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    enough = asset_factory.string(inverter)
    too_few = asset_factory.string(inverter)
    no_data = asset_factory.string(inverter)
    unmonitored = asset_factory.string(inverter, monitored=False)
    _readings(
        telemetry_session,
        plant,
        inverter,
        [(enough, _MIN_SAMPLES), (too_few, _MIN_SAMPLES - 1), (unmonitored, 5)],
    )

    report = _builder(application_session, telemetry_session).rebuild(plant.id)

    assert report.version == 1
    assert report.samples_used == 2 * _MIN_SAMPLES - 1
    assert report.cells_written == 2
    assert report.strings_with_string_cells == 1
    assert report.strings_insufficient == tuple(sorted([too_few.code, no_data.code]))
    assert report.strings_without_samples == (no_data.code,)
    assert {p.string_id for p in _profiles(application_session, [too_few])} == {
        too_few.id
    }
