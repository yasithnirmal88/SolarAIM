from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import install_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.api.v1.health import StoreCheck, build_health_router
from app.api.v1.router import OPENAPI_TAGS, router as api_v1_router
from app.core.config import Settings, cors_origin_list, get_settings
from app.core.logging import configure_logging
from app.database.application import application_store_is_up
from app.database.telemetry import telemetry_store_is_up
from app.scheduler.runner import start_scheduler
from app.services.configuration.service import overlay_settings


def create_app(
    *,
    application_store_check: StoreCheck | None = None,
    telemetry_store_check: StoreCheck | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    if application_store_check is None:
        application_store_check = application_store_is_up
    if telemetry_store_check is None:
        telemetry_store_check = telemetry_store_is_up

    resolved = settings if settings is not None else get_settings()
    configure_logging(resolved)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        overlay_settings(resolved)
        scheduler = start_scheduler(resolved) if resolved.scheduler_enabled else None
        app.state.scheduler = scheduler
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)

    app = FastAPI(lifespan=lifespan, openapi_tags=OPENAPI_TAGS)
    app.state.settings = resolved
    app.state.scheduler = None
    app.include_router(
        build_health_router(
            application_store_check=application_store_check,
            telemetry_store_check=telemetry_store_check,
        )
    )
    app.include_router(api_v1_router)
    if resolved.app_env == "test":
        # Imported only for this env, so other apps do not register the path.
        from app.api.v1.demo_scenario import router as demo_scenario_router

        app.include_router(demo_scenario_router, prefix="/api/v1")
    install_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origin_list(resolved.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    return app


app = create_app()
