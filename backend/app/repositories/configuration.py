from fnmatch import fnmatchcase
from typing import Any

from sqlalchemy import select

from app.models.application.configuration import SystemConfiguration
from app.repositories.base import Repository, RepositoryError

_SECRET_KEY_PATTERNS = ("*secret*", "*password*", "*token*")


def _reject_secret_key(key: str) -> None:
    folded = key.casefold()
    if any(fnmatchcase(folded, pattern) for pattern in _SECRET_KEY_PATTERNS):
        raise RepositoryError("configuration key is not allowed")


class ConfigurationRepository(Repository):
    def get(self, category: str, key: str) -> SystemConfiguration | None:
        _reject_secret_key(key)
        return self._find(category, key)

    def upsert(
        self, category: str, key: str, value_json: Any
    ) -> SystemConfiguration:
        _reject_secret_key(key)
        existing = self._find(category, key)
        if existing is None:
            created = SystemConfiguration(
                category=category,
                key=key,
                value_json=value_json,
            )
            self._persist(created)
            return created
        existing.value_json = value_json
        self._session.flush()
        return existing

    def _find(self, category: str, key: str) -> SystemConfiguration | None:
        return self._session.scalar(
            select(SystemConfiguration).where(
                SystemConfiguration.category == category,
                SystemConfiguration.key == key,
            )
        )
