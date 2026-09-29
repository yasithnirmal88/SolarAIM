from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from mock_fusionsolar.settings import Settings


class HealthBody(BaseModel):
    loaded_files: int
    row_counts: dict[str, int]
    date_coverage: list[str]


def count_xlsx_files(reports_dir: Path) -> int:
    if not reports_dir.is_dir():
        return 0
    return sum(
        1
        for path in reports_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".xlsx"
    )


def build_health_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health() -> HealthBody:
        return HealthBody(
            loaded_files=count_xlsx_files(settings.reports_dir),
            row_counts={},
            date_coverage=[],
        )

    return router
