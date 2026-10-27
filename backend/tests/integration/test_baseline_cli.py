"""CLI rebuild writes a version and prints one report line per plant."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.__main__ import main
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.baseline import BaselineProfile
from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from tests.conftest import AssetFactory

# 05:30Z is 11:00 in Asia/Colombo. Twelve readings at 5 minutes stay in that hour.
_START = datetime(2026, 9, 10, 5, 30, tzinfo=UTC)
_SAMPLES = 12
_END = _START + timedelta(minutes=5 * (_SAMPLES - 1))
_WINDOW_DAYS = 7


def test_rebuild_baselines_prints_a_report_and_advances_the_version(
    committed_application_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("BASELINE_MIN_SAMPLES", "12")
    monkeypatch.setenv("BASELINE_MIN_IRRADIANCE_W_M2", "50")
    monkeypatch.setenv("BASELINE_IRRADIANCE_BUCKET_W_M2", "100")
    with committed_application_sessions() as session:
        assets = AssetFactory(session)
        plant = assets.plant(code="plant-a", timezone="Asia/Colombo")
        inverter = assets.inverter(plant)
        full = assets.string(inverter, code="pv01")
        thin = assets.string(inverter, code="pv02")
        session.commit()
        plant_id = plant.id
        inverter_id = inverter.id
        full_id = full.id
        thin_id = thin.id

    with get_telemetry_session_factory()() as session:
        _load_readings(session, plant_id, inverter_id, full_id, thin_id)
        session.commit()

    code = main(["rebuild-baselines", "--window-days", str(_WINDOW_DAYS)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == _line(1)
    assert _versions(committed_application_sessions, full_id) == {1: True}

    code = main(["rebuild-baselines", "--window-days", str(_WINDOW_DAYS)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == _line(2)
    assert _versions(committed_application_sessions, full_id) == {
        1: False,
        2: True,
    }


def test_rebuild_baselines_exits_zero_when_a_plant_has_no_readings(
    committed_application_sessions: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    with committed_application_sessions() as session:
        assets = AssetFactory(session)
        plant = assets.plant(code="plant-empty", timezone="Asia/Colombo")
        assets.string(assets.inverter(plant), code="pv01")
        session.commit()

    code = main(["rebuild-baselines"])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert captured.out.strip() == (
        "code=plant-empty version=none window= samples_used=0 "
        "cells_written=0 coverage=0/1 insufficient=pv01 no_samples=1"
    )


def test_rebuild_baselines_rejects_a_bad_window(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["rebuild-baselines", "--window-days", "0"]) == 2
    captured = capsys.readouterr()
    assert "--window-days must be a positive integer" in captured.err

    assert main(["rebuild-baselines", "--days", "1"]) == 2


def _line(version: int) -> str:
    start = _END - timedelta(days=_WINDOW_DAYS)
    return (
        f"code=plant-a version={version} "
        f"window={start.isoformat()}..{_END.isoformat()} "
        f"samples_used=13 cells_written=2 coverage=1/2 insufficient=pv02 "
        "no_samples=0"
    )


def _versions(
    factory: sessionmaker[Session], string_id: uuid.UUID
) -> dict[int, bool]:
    with factory() as session:
        rows = session.scalars(
            select(BaselineProfile).where(BaselineProfile.string_id == string_id)
        ).all()
    return {row.version: row.effective for row in rows}


def _load_readings(
    session: Session,
    plant_id: uuid.UUID,
    inverter_id: uuid.UUID,
    full_id: uuid.UUID,
    thin_id: uuid.UUID,
) -> None:
    for step in range(_SAMPLES):
        at = _START + timedelta(minutes=5 * step)
        cycle_id = uuid.uuid4()
        session.add(
            InverterReading(
                inverter_id=inverter_id,
                observed_at=at,
                ingestion_cycle_id=cycle_id,
                source_key="mock",
                active_power_kw=20.0,
                status_text="Grid connected",
                status_norm="producing",
            )
        )
        session.add(
            EnvironmentReading(
                plant_id=plant_id,
                observed_at=at,
                ingestion_cycle_id=cycle_id,
                source_key="mock",
                irradiance_w_m2=650.0,
            )
        )
        session.add(
            StringReading(
                string_id=full_id,
                observed_at=at,
                ingestion_cycle_id=cycle_id,
                source_key="mock",
                source_record_id=f"{full_id}-{at.isoformat()}",
                current_a=5.0 + step,
                voltage_v=600.0,
                quality="ok",
            )
        )
        if step == 0:
            session.add(
                StringReading(
                    string_id=thin_id,
                    observed_at=at,
                    ingestion_cycle_id=cycle_id,
                    source_key="mock",
                    source_record_id=f"{thin_id}-{at.isoformat()}",
                    current_a=4.0,
                    voltage_v=600.0,
                    quality="ok",
                )
            )
    session.flush()
