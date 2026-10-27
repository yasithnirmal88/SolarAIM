from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.assets import router as assets_router
from app.api.v1.auth import router as auth_router
from app.api.v1.baselines import router as baselines_router
from app.api.v1.configuration import router as configuration_router
from app.api.v1.cycles import router as cycles_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.operations import router as operations_router
from app.api.v1.performance import router as performance_router
from app.api.v1.readings import router as readings_router
from app.api.v1.users import router as users_router

OPENAPI_TAGS: list[dict[str, str]] = [
    {
        "name": "auth",
        "description": (
            "Sign in and read the current account. "
            "Example login: POST /api/v1/auth/login "
            '{"username": "master", "password": "change-me"} '
            "returns access_token, token_type bearer, and expires_at."
        ),
    },
    {
        "name": "assets",
        "description": "Plants, inverters, and strings.",
    },
    {
        "name": "readings",
        "description": "String readings, environment history, and latest values.",
    },
    {
        "name": "performance",
        "description": (
            "Daily performance ratio, string energy lost, and its LKR value, "
            "with CSV and PDF exports."
        ),
    },
    {
        "name": "cycles",
        "description": "Ingestion cycles, potential flags, and evaluations.",
    },
    {
        "name": "baselines",
        "description": "Baseline cells for a string.",
    },
    {
        "name": "alerts",
        "description": "Confirmed alerts.",
    },
    {
        "name": "maintenance",
        "description": "Maintenance tasks.",
    },
    {
        "name": "configuration",
        "description": (
            "Non-secret detection, baseline, ingestion, notification, and "
            "economics settings."
        ),
    },
    {
        "name": "operations",
        "description": "Synchronous operator actions.",
    },
    {
        "name": "users",
        "description": (
            "Accounts and roles. Administrator only. "
            "A role change applies the next time that account signs in."
        ),
    },
    {
        "name": "health",
        "description": "Process and database checks. No token required.",
    },
]

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(assets_router)
router.include_router(readings_router)
router.include_router(performance_router)
router.include_router(cycles_router)
router.include_router(baselines_router)
router.include_router(alerts_router)
router.include_router(maintenance_router)
router.include_router(configuration_router)
router.include_router(operations_router)
router.include_router(users_router)
