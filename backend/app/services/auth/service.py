"""Password hashing and JWT access tokens for the master user."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.audit.service import AuditService

_hasher = PasswordHasher()
_dummy_hash: str | None = None


class InvalidCredentialsError(Exception):
    """Username is unknown or the password does not match."""


class InactiveUserError(Exception):
    """The account exists but is not allowed to sign in."""


class TokenError(Exception):
    """The access token is missing, invalid, or expired."""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def issue_token(user: User, now: datetime) -> tuple[str, datetime]:
    settings = get_settings()
    return _issue_token(user, now, settings)


def decode_token(token: str) -> uuid.UUID:
    settings = get_settings()
    return _decode_token(token, settings)


def _issue_token(
    user: User, now: datetime, settings: Settings
) -> tuple[str, datetime]:
    expires_at = now + timedelta(minutes=settings.jwt_expires_minutes)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": expires_at,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_at


def _decode_token(token: str, settings: Settings) -> uuid.UUID:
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
        return uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise TokenError("invalid token") from exc


def _timing_hash() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash("timing-dummy")
    return _dummy_hash


class AuthService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._users = UserRepository(session)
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
        token, expires_at = issue_token(user, datetime.now(UTC))
        self._audit.record(user.id, "auth.login", "user", username, {})
        self._session.commit()
        return token, expires_at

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
