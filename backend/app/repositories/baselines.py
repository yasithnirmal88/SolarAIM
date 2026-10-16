import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select, update

from app.models.application.baseline import BaselineProfile
from app.repositories.base import Repository


class BaselineRepository(Repository):
    def add(self, profile: BaselineProfile) -> BaselineProfile:
        self._persist(profile)
        return profile

    def add_many(self, profiles: Sequence[BaselineProfile]) -> None:
        self._session.add_all(profiles)
        self._session.flush()

    def latest_version(self, string_ids: Sequence[uuid.UUID]) -> int:
        latest = self._session.scalar(
            select(func.max(BaselineProfile.version)).where(
                BaselineProfile.string_id.in_(tuple(string_ids))
            )
        )
        return latest or 0

    def set_effective_version(
        self, version: int, string_ids: Sequence[uuid.UUID]
    ) -> None:
        self._session.execute(
            update(BaselineProfile)
            .where(BaselineProfile.string_id.in_(tuple(string_ids)))
            .values(effective=BaselineProfile.version == version)
        )
        self._session.flush()

    def delete_versions_before(
        self, version: int, string_ids: Sequence[uuid.UUID]
    ) -> None:
        self._session.execute(
            delete(BaselineProfile).where(
                BaselineProfile.string_id.in_(tuple(string_ids)),
                BaselineProfile.version < version,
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

    def list_effective(self, string_ids: Sequence[uuid.UUID]) -> list[BaselineProfile]:
        if not string_ids:
            return []
        statement = select(BaselineProfile).where(
            BaselineProfile.string_id.in_(tuple(string_ids)),
            BaselineProfile.effective.is_(True),
        )
        return list(self._session.scalars(statement).all())

    def effective_version(self, string_id: uuid.UUID) -> int | None:
        version = self._session.scalar(
            select(func.max(BaselineProfile.version)).where(
                BaselineProfile.string_id == string_id,
                BaselineProfile.effective.is_(True),
            )
        )
        return None if version is None else int(version)

    def list_for_string(
        self, string_id: uuid.UUID, version: int
    ) -> list[BaselineProfile]:
        statement = (
            select(BaselineProfile)
            .where(
                BaselineProfile.string_id == string_id,
                BaselineProfile.version == version,
            )
            .order_by(
                BaselineProfile.month,
                BaselineProfile.hour_of_day_local,
                BaselineProfile.irradiance_bucket,
            )
        )
        return list(self._session.scalars(statement).all())
