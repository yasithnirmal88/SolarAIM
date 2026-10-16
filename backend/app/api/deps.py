from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.models.application.user import User
from app.services.auth.service import AuthService, TokenError, decode_token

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
        user_id = decode_token(credentials.credentials)
    except TokenError:
        raise HTTPException(status_code=401, detail="unauthenticated") from None
    user = AuthService(session).get_user(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="unauthenticated")
    request.state.user_id = str(user.id)
    if not user.active:
        raise HTTPException(status_code=403, detail="forbidden")
    return user


def require_permission(name: str) -> Callable[..., User]:
    def _require(user: User = Depends(get_current_user)) -> User:
        return user

    _require.__name__ = f"require_{name}"
    return _require
