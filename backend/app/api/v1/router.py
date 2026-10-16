from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.assets import router as assets_router
from app.api.v1.auth import router as auth_router
from app.api.v1.baselines import router as baselines_router
from app.api.v1.configuration import router as configuration_router
from app.api.v1.cycles import router as cycles_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.operations import router as operations_router
from app.api.v1.readings import router as readings_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(assets_router)
router.include_router(readings_router)
router.include_router(cycles_router)
router.include_router(baselines_router)
router.include_router(alerts_router)
router.include_router(maintenance_router)
router.include_router(configuration_router)
router.include_router(operations_router)
