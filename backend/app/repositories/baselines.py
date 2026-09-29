import uuid

from sqlalchemy import func, select, update

from app.models.application.baseline import BaselineProfile
from app.repositories.base import Repository


class BaselineRepository(Repository):
    def add(self, profile: BaselineProfile) -> BaselineProfile:
        self._persist(profile)
        return profile

    def latest_version(self) -> int:
        latest = self._session.scalar(select(func.max(BaselineProfile.version)))
        return latest or 0

    def set_effective_version(self, version: int) -> None:
        self._session.execute(
            update(BaselineProfile).values(
                effective=BaselineProfile.version == version
            )
        )
        self._session.flush()

    def get_effective_cell(
        self,
        string_id: uuid.UUID,
        irradiance_bucket: int,
        hour_of_day_local: int,
        month: int,
    ) -> BaselineProfile | None:
        return self._session.scalar(
            select(BaselineProfile).where(
                BaselineProfile.string_id == string_id,
                BaselineProfile.irradiance_bucket == irradiance_bucket,
                BaselineProfile.hour_of_day_local == hour_of_day_local,
                BaselineProfile.month == month,
                BaselineProfile.effective.is_(True),
            )
        )
