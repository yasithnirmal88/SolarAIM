"""Administrator changes to accounts. The caller commits through this service."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.application.role import Role, UserRole
from app.models.application.user import User
from app.repositories.base import RepositoryError
from app.repositories.roles import RoleRepository
from app.repositories.users import UserRepository
from app.services.audit.service import AuditService
from app.services.auth.roles import ROLE_ADMINISTRATOR, ROLE_NAMES
from app.services.auth.service import hash_password, validate_password

_USERNAME_MAX = 64
_EMAIL_MAX = 320


@dataclass(frozen=True)
class UserAccount:
    id: uuid.UUID
    username: str
    email: str | None
    active: bool
    role: str
    must_change_password: bool
    receive_alert_emails: bool


class UserAdminService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._roles = RoleRepository(session)
        self._audit = AuditService(session)

    def list_users(self) -> list[UserAccount]:
        statement = (
            select(User, Role.name)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .order_by(User.username, User.id)
        )
        return [
            _account(user, role_name)
            for user, role_name in self._session.execute(statement)
        ]

    def create_user(
        self,
        actor_id: uuid.UUID,
        username: str,
        password: str,
        email: str | None,
        role: str,
        receive_alert_emails: bool,
    ) -> UserAccount:
        username = _username(username)
        email = _email(email)
        role = _role(role)
        validate_password(password)
        user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            active=True,
            must_change_password=True,
            receive_alert_emails=receive_alert_emails,
        )
        try:
            self._users.add(user)
            self._roles.assign(user.id, role)
        except RepositoryError as exc:
            raise ValidationError(str(exc)) from exc
        self._audit.record(
            actor_id,
            "user.create",
            "user",
            str(user.id),
            {
                "username": username,
                "role": role,
                "active": True,
                "receive_alert_emails": receive_alert_emails,
            },
        )
        self._session.commit()
        return _account(user, role)

    def update_user(
        self,
        actor_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str | None,
        active: bool | None,
        receive_alert_emails: bool | None,
    ) -> UserAccount:
        user = self._require(user_id)
        current_role = self._roles.name_for_user(user.id)
        if current_role is None:
            raise NotFoundError("user does not exist")
        if role is None and active is None and receive_alert_emails is None:
            raise ValidationError("no changes were provided")
        changes: dict[str, object] = {}
        next_role = current_role if role is None else _role(role)
        next_active = user.active if active is None else active
        self._guard_administrator_access(
            actor_id, user, current_role, next_role, next_active
        )
        if role is not None:
            if next_role != current_role:
                self._roles.assign(user.id, next_role)
                changes["role"] = {"from": current_role, "to": next_role}
        if active is not None and active != user.active:
            previous = user.active
            self._users.set_active(user.id, active)
            changes["active"] = {"from": previous, "to": active}
        if (
            receive_alert_emails is not None
            and receive_alert_emails != user.receive_alert_emails
        ):
            previous = user.receive_alert_emails
            self._users.set_receive_alert_emails(user.id, receive_alert_emails)
            changes["receive_alert_emails"] = {
                "from": previous,
                "to": receive_alert_emails,
            }
        if changes:
            self._audit.record(
                actor_id,
                "user.update",
                "user",
                str(user.id),
                changes,
            )
            self._session.commit()
        return _account(user, next_role)

    def _guard_administrator_access(
        self,
        actor_id: uuid.UUID,
        user: User,
        current_role: str,
        next_role: str,
        next_active: bool,
    ) -> None:
        """Refuse a change that would lock administrators out.

        The signed-in administrator cannot deactivate their own account or
        remove their own Administrator role: the token they hold would start
        failing every request with 403 and nobody could undo it from the UI.
        For any account, the last active Administrator must stay one.
        """
        keeps_admin = next_active and next_role == ROLE_ADMINISTRATOR
        if keeps_admin:
            return
        if user.id == actor_id:
            if not next_active and user.active:
                raise ValidationError("you cannot deactivate your own account")
            if current_role == ROLE_ADMINISTRATOR and next_role != current_role:
                raise ValidationError(
                    "you cannot remove the Administrator role from your own account"
                )
        if (
            current_role == ROLE_ADMINISTRATOR
            and user.active
            and self._active_administrator_count() <= 1
        ):
            raise ValidationError("at least one active Administrator is required")

    def _active_administrator_count(self) -> int:
        statement = (
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name == ROLE_ADMINISTRATOR, User.active.is_(True))
        )
        return len(list(self._session.scalars(statement)))

    def reset_password(
        self, actor_id: uuid.UUID, user_id: uuid.UUID, password: str
    ) -> None:
        user = self._require(user_id)
        validate_password(password)
        self._users.update_password_hash(user.id, hash_password(password))
        self._users.set_must_change_password(user.id, True)
        self._audit.record(
            actor_id,
            "user.reset_password",
            "user",
            str(user.id),
            {},
        )
        self._session.commit()

    def _require(self, user_id: uuid.UUID) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("user does not exist")
        return user


def _account(user: User, role: str) -> UserAccount:
    return UserAccount(
        id=user.id,
        username=user.username,
        email=user.email,
        active=user.active,
        role=role,
        must_change_password=user.must_change_password,
        receive_alert_emails=user.receive_alert_emails,
    )


def _username(username: str) -> str:
    cleaned = username.strip()
    if cleaned == "" or len(cleaned) > _USERNAME_MAX:
        raise ValidationError("username is not valid")
    return cleaned


def _email(email: str | None) -> str | None:
    if email is None:
        return None
    cleaned = email.strip()
    if cleaned == "":
        return None
    if len(cleaned) > _EMAIL_MAX or "@" not in cleaned:
        raise ValidationError("email is not valid")
    return cleaned


def _role(role: str) -> str:
    if role not in ROLE_NAMES:
        raise ValidationError("role is not valid")
    return role
