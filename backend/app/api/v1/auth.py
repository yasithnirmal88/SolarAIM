import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, get_current_user
from app.models.application.user import User
from app.services.auth.service import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class MeResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str | None
    active: bool


@router.post("/login")
def login(
    body: LoginRequest,
    session: Session = Depends(get_app_session),
) -> TokenResponse:
    try:
        token, expires_at = AuthService(session).login(
            body.username, body.password
        )
    except InvalidCredentialsError:
        raise HTTPException(status_code=401, detail="unauthenticated") from None
    except InactiveUserError:
        raise HTTPException(status_code=403, detail="forbidden") from None
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_at=expires_at,
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> MeResponse:
    return MeResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        active=user.active,
    )


@router.post("/logout", status_code=204)
def logout(_user: User = Depends(get_current_user)) -> None:
    return None
