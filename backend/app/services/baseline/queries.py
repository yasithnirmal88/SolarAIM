"""List stored baseline cells for one string and version."""

import uuid

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models.application.baseline import BaselineProfile
from app.repositories.assets import AssetRepository
from app.repositories.baselines import BaselineRepository


class BaselineQuery:
    def __init__(self, session: Session) -> None:
        self._assets = AssetRepository(session)
        self._baselines = BaselineRepository(session)

    def cells(
        self, string_id: uuid.UUID, version: int | None
    ) -> list[BaselineProfile]:
        if self._assets.get_string(string_id) is None:
            raise NotFoundError(f"string {string_id} does not exist")
        chosen = version
        if chosen is None:
            chosen = self._baselines.effective_version(string_id)
        if chosen is None:
            return []
        return self._baselines.list_for_string(string_id, chosen)
