"""Password hashing and JWT access tokens."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ValidationError
from app.models.application.user import User
from app.repositories.roles import RoleRepository
from app.repositories.users import UserRepository
from app.services.audit.service import AuditService
from app.services.auth.roles import ROLE_NAMES

_hasher = PasswordHasher()
_dummy_hash: str | None = None


class InvalidCredentialsError(Exception):
    """Username is unknown or the password does not match."""


class InactiveUserError(Exception):
    """The account exists but is not allowed to sign in."""


class TokenError(Exception):
    """The access token is missing, invalid, or expired."""


class NoRoleError(Exception):
    """The account has no role, so a token cannot be issued."""


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    role: str | None


_PASSWORD_MAX = 128


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def issue_token(user: User, now: datetime, role: str) -> tuple[str, datetime]:
    settings = get_settings()
    return _issue_token(user, now, role, settings)


def decode_token(token: str) -> uuid.UUID:
    return decode_access_token(token).user_id


def decode_access_token(token: str) -> AccessTokenClaims:
    settings = get_settings()
    return _decode_access_token(token, settings)


def _issue_token(
    user: User, now: datetime, role: str, settings: Settings
) -> tuple[str, datetime]:
    if role not in ROLE_NAMES:
        raise ValueError(f"unknown role: {role}")
    expires_at = now + timedelta(minutes=settings.jwt_expires_minutes)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": expires_at,
            "role": role,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_at


def _decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise TokenError("invalid token") from exc
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise TokenError("invalid token") from exc
    role_claim = payload.get("role")
    role = role_claim if isinstance(role_claim, str) else None
    return AccessTokenClaims(user_id=user_id, role=role)


def validate_password(password: str) -> None:
    if password.strip() == "" or len(password) > _PASSWORD_MAX:
        raise ValidationError("password is not valid")


def _timing_hash() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash("timing-dummy")
    return _dummy_hash


class AuthService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._roles = RoleRepository(session)
        self._audit = AuditService(session)

    def get_user(self, user_id: uuid.UUID) -> User | None:
        return self._users.get(user_id)

    def login(self, username: str, password: str) -> tuple[str, datetime]:
        user = self._users.get_by_username(username)
        if user is None:
            verify_password(password, _timing_hash())
            self._record_failed(None, username)
            raise InvalidCredentialsError()
        if not verify_password(password, user.password_hash):
            self._record_failed(user.id, username)
            raise InvalidCredentialsError()
        if not user.active:
            self._record_failed(user.id, username)
            raise InactiveUserError()
        role = self._roles.name_for_user(user.id)
        if role is None:
            self._record_failed(user.id, username)
            raise NoRoleError()
        token, expires_at = issue_token(user, datetime.now(UTC), role)
        self._audit.record(user.id, "auth.login", "user", username, {})
        self._session.commit()
        return token, expires_at

    def change_password(
        self, user_id: uuid.UUID, current_password: str, new_password: str
    ) -> None:
        user = self._users.get(user_id)
        if user is None or not verify_password(
            current_password, user.password_hash
        ):
            raise ValidationError("current password does not match")
        validate_password(new_password)
        self._users.update_password_hash(user.id, hash_password(new_password))
        self._users.set_must_change_password(user.id, False)
        self._audit.record(
            user.id,
            "auth.password_changed",
            "user",
            str(user.id),
            {},
        )
        self._session.commit()

    def _record_failed(
        self, user_id: uuid.UUID | None, username: str
    ) -> None:
        self._audit.record(
            user_id,
            "auth.login_failed",
            "user",
            username,
            {},
        )
        self._session.commit()
