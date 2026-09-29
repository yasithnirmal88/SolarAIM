from fastapi import FastAPI

from app.api.v1.health import StoreCheck, build_health_router
from app.database.application import application_store_is_up
from app.database.telemetry import telemetry_store_is_up


def create_app(
    *,
    application_store_check: StoreCheck | None = None,
    telemetry_store_check: StoreCheck | None = None,
) -> FastAPI:
    if application_store_check is None:
        application_store_check = application_store_is_up
    if telemetry_store_check is None:
        telemetry_store_check = telemetry_store_is_up

    app = FastAPI()
    app.include_router(
        build_health_router(
            application_store_check=application_store_check,
            telemetry_store_check=telemetry_store_check,
        )
    )
    return app


app = create_app()
