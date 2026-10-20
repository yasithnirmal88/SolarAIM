from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, get_current_user, require_permission
from app.models.application.user import User
from app.schemas.configuration import (
    ConfigurationCategoryResponse,
    ConfigurationItem,
    ConfigurationUpdateRequest,
)
from app.scheduler.runner import reschedule
from app.services.configuration.service import ConfigurationService

router = APIRouter(prefix="/configuration", tags=["configuration"])
_SCHEDULE_KEYS = frozenset({"cycle_interval_minutes", "baseline_rebuild_hour_local"})


def _items(pairs: list[tuple[str, Any]]) -> list[ConfigurationItem]:
    return [ConfigurationItem(key=key, value=value) for key, value in pairs]


@router.get(
    "/{category}",
    summary="Read configuration",
    description="Return the live values for one allow-listed category.",
)
def get_configuration(
    category: str,
    request: Request,
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_app_session),
) -> ConfigurationCategoryResponse:
    items = ConfigurationService(session).read_category(
        category, request.app.state.settings
    )
    return ConfigurationCategoryResponse(category=category, items=_items(items))


@router.put(
    "/{category}/{key}",
    summary="Update a configuration value",
    description="Update one non-secret configuration value.",
)
def update_configuration(
    category: str,
    key: str,
    body: ConfigurationUpdateRequest,
    request: Request,
    user: User = Depends(require_permission("edit_configuration")),
    session: Session = Depends(get_app_session),
) -> ConfigurationItem:
    stored = ConfigurationService(session).update(
        category,
        key,
        body.value,
        user.id,
        request.app.state.settings,
    )
    scheduler = request.app.state.scheduler
    if scheduler is not None and key in _SCHEDULE_KEYS:
        reschedule(scheduler, request.app.state.settings)
    return ConfigurationItem(key=key, value=stored)
