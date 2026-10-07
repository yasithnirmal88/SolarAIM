from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from mock_fusionsolar.api.control import build_control_router
from mock_fusionsolar.api.data import build_catalog_router, build_readings_router
from mock_fusionsolar.api.health import build_health_router
from mock_fusionsolar.replay.clock import WallClock
from mock_fusionsolar.runtime import Runtime
from mock_fusionsolar.settings import Settings, get_settings

_UI_DIR = Path(__file__).resolve().parents[1] / "ui"


def create_app(
    settings: Settings | None = None,
    wall_clock: WallClock | None = None,
) -> FastAPI:
    resolved = get_settings() if settings is None else settings
    runtime = Runtime(resolved, wall_clock)
    app = FastAPI()
    app.state.runtime = runtime
    app.include_router(build_health_router(runtime), prefix="/api/v1")
    app.include_router(build_catalog_router(runtime), prefix="/api/v1")
    app.include_router(build_readings_router(runtime), prefix="/api/v1")
    app.include_router(build_control_router(runtime), prefix="/api/v1")
    app.mount("/ui", StaticFiles(directory=_UI_DIR, html=True), name="ui")
    return app


app = create_app()
