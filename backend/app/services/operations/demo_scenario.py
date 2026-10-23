"""Seed one flag and one open alert through ingestion and analysis.

The fixture and the two window runs live here. The test-only route is the
only importer.
"""

import json
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.application.assets import SolarString
from app.models.application.baseline import BaselineProfile
from app.repositories.alerts import AlertRepository
from app.repositories.anomaly import AnomalyRepository
from app.repositories.assets import AssetRepository
from app.repositories.baselines import BaselineRepository
from app.scheduler.jobs import IngestionWindowResult, run_ingestion_window
from app.services.assets.service import AssetSyncService
from app.sources.dto import (
    EnvironmentReadingDTO,
    InverterReadingDTO,
    SourceAsset,
    StringReadingDTO,
)
from app.sources.fake import FakeSourceClient

_WINDOWS = 2
# 05:30Z is 11:00 in Asia/Colombo. A 10-minute pair stays in local hour 11.
_START = datetime(2026, 9, 28, 5, 30, tzinfo=UTC)
_EXPECTED_A = 8.0
# 4.0 / 8.0 = 0.50: below the 0.60 low-current ratio, above zero current.
_FAULT_CURRENT_A = 4.0
_DAYLIGHT = 650.0
_TIMEZONE = "Asia/Colombo"
_LOW_CURRENT = "low_current"
_PLANT = "demo-scenario-plant"
_INVERTER = "demo-scenario-inverter"
_FLAG = "demo-scenario-flag"
_ALERT = "demo-scenario-alert"
_TOGGLE = "demo-scenario-toggle"
_STRINGS = (
    (_FLAG, "demo-inverter-01-pv01", "PV1", (_EXPECTED_A, _FAULT_CURRENT_A)),
    (_ALERT, "demo-inverter-01-pv02", "PV2", (_FAULT_CURRENT_A, _FAULT_CURRENT_A)),
    (_TOGGLE, "demo-inverter-01-pv03", "PV3", (_EXPECTED_A, _EXPECTED_A)),
)


@dataclass(frozen=True)
class DemoScenario:
    plant_id: uuid.UUID
    flag_string_id: uuid.UUID
    alert_id: uuid.UUID
    toggle_string_id: uuid.UUID


def run_demo_scenario(
    application: Session,
    telemetry: Session,
    settings: Settings,
) -> DemoScenario:
    """Ingest two consecutive daylight windows, then return the same ids again."""
    found = _completed(application)
    if found is not None:
        return found
    interval = timedelta(minutes=settings.cycle_interval_minutes)
    starts = [_START + index * interval for index in range(_WINDOWS)]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        _write_fixture(root, starts, starts[-1] + interval)
        source = FakeSourceClient(root)
        _prepare(application, source, settings, starts)
        for start in starts:
            _require_evaluated(
                run_ingestion_window(
                    application, telemetry, source, settings, start
                )
            )
    found = _completed(application)
    if found is None:
        raise RuntimeError("demo scenario did not leave a flag and an open alert")
    return found


def _completed(session: Session) -> DemoScenario | None:
    source_key = FakeSourceClient.source_key
    assets = AssetRepository(session)
    plant = assets.get_plant_by_source(source_key, _PLANT)
    flag = assets.get_string_by_source(source_key, _FLAG)
    alert_string = assets.get_string_by_source(source_key, _ALERT)
    toggle = assets.get_string_by_source(source_key, _TOGGLE)
    if plant is None or flag is None or alert_string is None or toggle is None:
        return None
    state = AnomalyRepository(session).get_state(flag.id, _LOW_CURRENT)
    if state is None or state.state != "potential":
        return None
    alert = AlertRepository(session).get_active(alert_string.id, _LOW_CURRENT)
    if alert is None:
        return None
    return DemoScenario(
        plant_id=plant.id,
        flag_string_id=flag.id,
        alert_id=alert.id,
        toggle_string_id=toggle.id,
    )


def _prepare(
    application: Session,
    source: FakeSourceClient,
    settings: Settings,
    starts: list[datetime],
) -> None:
    AssetSyncService(application, source).sync(source.source_key)
    assets = AssetRepository(application)
    strings = []
    for source_id, _code, _name, _currents in _STRINGS:
        solar_string = assets.get_string_by_source(source.source_key, source_id)
        if solar_string is None:
            raise RuntimeError(f"demo string {source_id} was not synced")
        strings.append(solar_string)
    BaselineRepository(application).add_many(
        _baseline_cells(strings, settings, starts)
    )
    application.commit()


def _baseline_cells(
    strings: list[SolarString],
    settings: Settings,
    starts: list[datetime],
) -> list[BaselineProfile]:
    zone = ZoneInfo(_TIMEZONE)
    width = settings.baseline_irradiance_bucket_w_m2
    bucket = math.floor(_DAYLIGHT / width) * width
    cells: set[tuple[int, int, int]] = set()
    for start in starts:
        local = start.astimezone(zone)
        cells.add((bucket, local.hour, local.month))
    built_from_end = starts[0]
    built_from_start = built_from_end - timedelta(days=30)
    profiles: list[BaselineProfile] = []
    for solar_string in strings:
        string_id = solar_string.id
        for cell_bucket, hour, month in cells:
            profiles.append(
                BaselineProfile(
                    string_id=string_id,
                    irradiance_bucket=cell_bucket,
                    hour_of_day_local=hour,
                    month=month,
                    version=1,
                    expected_current_a=_EXPECTED_A,
                    p10_current_a=7.0,
                    p90_current_a=9.0,
                    sample_count=36,
                    built_from_start=built_from_start,
                    built_from_end=built_from_end,
                    built_at=built_from_end,
                    effective=True,
                )
            )
    return profiles


def _write_fixture(
    directory: Path, starts: list[datetime], source_time: datetime
) -> None:
    """DTO JSON in the same shape as the detection scenario fixtures."""
    directory.mkdir(parents=True, exist_ok=True)
    assets = [
        SourceAsset(
            kind="plant",
            source_key=FakeSourceClient.source_key,
            source_asset_id=_PLANT,
            parent_source_asset_id=None,
            code=_PLANT,
            name="Demo scenario plant",
            extra={"timezone": _TIMEZONE},
        ),
        SourceAsset(
            kind="inverter",
            source_key=FakeSourceClient.source_key,
            source_asset_id=_INVERTER,
            parent_source_asset_id=_PLANT,
            code="demo-inverter-01",
            name="Demo Inverter 01",
            extra={"logger_code": "demo"},
        ),
    ]
    for source_id, code, name, _currents in _STRINGS:
        assets.append(
            SourceAsset(
                kind="string",
                source_key=FakeSourceClient.source_key,
                source_asset_id=source_id,
                parent_source_asset_id=_INVERTER,
                code=code,
                name=name,
                monitored_hint=True,
            )
        )
    strings: list[StringReadingDTO] = []
    inverters: list[InverterReadingDTO] = []
    environment: list[EnvironmentReadingDTO] = []
    for index, at in enumerate(starts):
        inverters.append(
            InverterReadingDTO(
                source_asset_id=_INVERTER,
                observed_at=at,
                active_power_kw=40.0,
                status_text="Grid connected",
                daily_energy_kwh=None,
                internal_temp_c=None,
            )
        )
        environment.append(
            EnvironmentReadingDTO(
                plant_source_asset_id=_PLANT,
                observed_at=at,
                irradiance_w_m2=_DAYLIGHT,
                ambient_temp_c=None,
                module_temp_c=None,
                wind_speed_ms=None,
            )
        )
        for source_id, _code, _name, currents in _STRINGS:
            strings.append(
                StringReadingDTO(
                    source_asset_id=source_id,
                    observed_at=at,
                    current_a=currents[index],
                    voltage_v=610.0,
                )
            )
    readings = {
        "source_time": source_time.isoformat(),
        "strings": [row.model_dump(mode="json") for row in strings],
        "inverters": [row.model_dump(mode="json") for row in inverters],
        "environment": [row.model_dump(mode="json") for row in environment],
        "plant": [],
    }
    (directory / "assets.json").write_bytes(
        TypeAdapter(list[SourceAsset]).dump_json(assets)
    )
    (directory / "readings.json").write_text(json.dumps(readings), encoding="utf-8")


def _require_evaluated(result: IngestionWindowResult) -> None:
    evaluation = result.evaluation
    if (
        result.status == "succeeded"
        and evaluation is not None
        and evaluation.status == "evaluated"
    ):
        return
    skip = None if evaluation is None else evaluation.skip_reason
    status = None if evaluation is None else evaluation.status
    raise RuntimeError(
        "demo window failed "
        f"status={result.status} error={result.error_summary} "
        f"evaluation={status} skip={skip}"
    )
