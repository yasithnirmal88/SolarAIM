import uuid

from sqlalchemy import select

from app.models.application.role import Role, UserRole
from app.repositories.base import Repository, RepositoryError


class RoleRepository(Repository):
    def add(self, role: Role) -> Role:
        self._persist(role)
        return role

    def get_by_name(self, name: str) -> Role | None:
        return self._session.scalar(select(Role).where(Role.name == name))

    def name_for_user(self, user_id: uuid.UUID) -> str | None:
        statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
        )
        return self._session.scalar(statement)

    def assign(self, user_id: uuid.UUID, role_name: str) -> None:
        role = self.get_by_name(role_name)
        if role is None:
            raise RepositoryError("role does not exist")
        existing = self._session.get(UserRole, user_id)
        if existing is None:
            self._persist(UserRole(user_id=user_id, role_id=role.id))
            return
        existing.role_id = role.id
        self._session.flush()
