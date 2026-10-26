from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.user import User
from app.services.auth.permissions import PERMISSIONS, role_has_permission
from app.services.auth.service import (
    AuthService,
    TokenError,
    decode_access_token,
)

_bearer = HTTPBearer(auto_error=False)


@contextmanager
def _session(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_app_session() -> Iterator[Session]:
    with _session(get_application_session_factory()) as session:
        yield session


def get_telemetry_session() -> Iterator[Session]:
    with _session(get_telemetry_session_factory()) as session:
        yield session


def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer)
    ],
    session: Session = Depends(get_app_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="unauthenticated")
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError:
        raise HTTPException(status_code=401, detail="unauthenticated") from None
    user = AuthService(session).get_user(claims.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="unauthenticated")
    request.state.user_id = str(user.id)
    request.state.token_role = claims.role
    if not user.active:
        raise HTTPException(status_code=403, detail="forbidden")
    return user


_PASSWORD_CHANGE_ROUTES = frozenset(
    {
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout"),
        ("POST", "/api/v1/auth/change-password"),
    }
)


def _allows_password_change(request: Request) -> bool:
    path = request.url.path
    if len(path) > 1:
        path = path.rstrip("/")
    return (request.method.upper(), path) in _PASSWORD_CHANGE_ROUTES


def require_permission(name: str) -> Callable[..., User]:
    if name not in PERMISSIONS:
        raise ValueError(f"unknown permission: {name}")

    def _require(
        request: Request,
        user: User = Depends(get_current_user),
    ) -> User:
        role = getattr(request.state, "token_role", None)
        if not isinstance(role, str) or not role_has_permission(role, name):
            raise HTTPException(status_code=403, detail="forbidden")
        if user.must_change_password and not _allows_password_change(request):
            raise HTTPException(
                status_code=403, detail="password_change_required"
            )
        return user

    setattr(_require, "permission_name", name)
    _require.__name__ = f"require_{name}"
    return _require
