from collections.abc import Sequence
from datetime import date

from fastapi import FastAPI

from mock_fusionsolar.api.data import build_readings_router
from mock_fusionsolar.api.health import build_health_router
from mock_fusionsolar.loader.xlsx import LoadedReport, load_reports
from mock_fusionsolar.model.catalog import build_catalog
from mock_fusionsolar.model.series import build_store
from mock_fusionsolar.replay.clock import SimulatedClock
from mock_fusionsolar.replay.faults import FaultStore
from mock_fusionsolar.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = get_settings() if settings is None else settings
    reports = _load_reports(resolved)
    catalog = build_catalog(
        reports,
        resolved.plant_timezone,
        resolved.unmonitored_hint_max_current_a,
    )
    store = build_store(reports)
    app = FastAPI()
    app.include_router(build_health_router(resolved), prefix="/api/v1")
    app.include_router(
        build_readings_router(
            catalog,
            store,
            _clock(resolved, reports),
            FaultStore(),
        ),
        prefix="/api/v1",
    )
    return app


def _load_reports(settings: Settings) -> list[LoadedReport]:
    if not settings.reports_dir.is_dir():
        return []
    return load_reports(settings.reports_dir, settings.plant_timezone)


def _clock(
    settings: Settings, reports: Sequence[LoadedReport]
) -> SimulatedClock | None:
    covered = _covered_dates(reports)
    if not covered and settings.replay_start is None:
        return None
    return SimulatedClock(
        plant_timezone=settings.plant_timezone,
        covered_dates=covered,
        replay_start=settings.replay_start,
        speed=settings.default_clock_speed,
    )


def _covered_dates(reports: Sequence[LoadedReport]) -> list[date]:
    return sorted({day for report in reports for day in report.covered_dates})


app = create_app()
