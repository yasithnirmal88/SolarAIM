from fastapi import APIRouter
from pydantic import BaseModel

from mock_fusionsolar.runtime import Runtime


class HealthBody(BaseModel):
    loaded_files: int
    row_counts: dict[str, int]
    date_coverage: list[str]


def build_health_router(runtime: Runtime) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health() -> HealthBody:
        return HealthBody(
            loaded_files=runtime.loaded_files,
            row_counts=dict(runtime.row_counts),
            date_coverage=[day.isoformat() for day in runtime.covered_dates],
        )

    return router
