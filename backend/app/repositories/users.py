import uuid

from sqlalchemy import select

from app.models.application.user import User
from app.repositories.base import Repository, RepositoryError


class UserRepository(Repository):
    def add(self, user: User) -> User:
        if self.get_by_username(user.username) is not None:
            raise RepositoryError("duplicate username")
        if user.email is not None and self.get_by_email(user.email) is not None:
            raise RepositoryError("duplicate email")
        self._persist(user)
        return user

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_username(self, username: str) -> User | None:
        return self._session.scalar(select(User).where(User.username == username))

    def get_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email))

    def update_password_hash(self, user_id: uuid.UUID, password_hash: str) -> User:
        user = self._require(user_id)
        user.password_hash = password_hash
        self._session.flush()
        return user

    def set_active(self, user_id: uuid.UUID, active: bool) -> User:
        user = self._require(user_id)
        user.active = active
        self._session.flush()
        return user

    def _require(self, user_id: uuid.UUID) -> User:
        user = self.get(user_id)
        if user is None:
            raise RepositoryError("user does not exist")
        return user
