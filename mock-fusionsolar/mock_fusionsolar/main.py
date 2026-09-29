from fastapi import FastAPI

from mock_fusionsolar.api.health import build_health_router
from mock_fusionsolar.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = get_settings() if settings is None else settings
    app = FastAPI()
    app.include_router(build_health_router(resolved), prefix="/api/v1")
    return app


app = create_app()
