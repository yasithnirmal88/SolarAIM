from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse

StoreCheck = Callable[[], bool]


def _store_status(check: StoreCheck) -> str:
    try:
        return "up" if check() else "down"
    except Exception:
        return "down"


def build_health_router(
    application_store_check: StoreCheck,
    telemetry_store_check: StoreCheck,
) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get(
        "/health/live",
        summary="Liveness",
        description="The process is up. No database check.",
    )
    def live() -> dict[str, str]:
        return {"status": "live"}

    @router.get(
        "/health/ready",
        summary="Readiness",
        description="Both databases are reachable.",
    )
    def ready() -> JSONResponse:
        application = _store_status(application_store_check)
        telemetry = _store_status(telemetry_store_check)
        stores_ready = application == "up" and telemetry == "up"
        return JSONResponse(
            status_code=200 if stores_ready else 503,
            content={
                "status": "ready" if stores_ready else "not_ready",
                "application": application,
                "telemetry": telemetry,
            },
        )

    return router
