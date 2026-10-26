import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.user import User
from app.services.auth.permissions import permission_names
from app.services.auth.service import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
    NoRoleError,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"username": "master", "password": "change-me"}]
        }
    )

    username: str = Field(examples=["master"])
    password: str = Field(examples=["change-me"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class MeResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str | None
    active: bool
    role: str
    permissions: list[str]
    must_change_password: bool


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str
    new_password: str


@router.post(
    "/login",
    summary="Log in",
    description="Exchange a username and password for a bearer access token.",
)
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
    except (InactiveUserError, NoRoleError):
        raise HTTPException(status_code=403, detail="forbidden") from None
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_at=expires_at,
    )


@router.get(
    "/me",
    summary="Current user",
    description=(
        "Return the account and the role stored in this access token. "
        "A role change takes effect the next time the account signs in. "
        "Until then this token keeps the role it was signed with."
    ),
)
def me(
    request: Request,
    user: User = Depends(require_permission("view")),
) -> MeResponse:
    role = request.state.token_role
    if not isinstance(role, str):
        raise HTTPException(status_code=403, detail="forbidden")
    return MeResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        active=user.active,
        role=role,
        permissions=permission_names(role),
        must_change_password=user.must_change_password,
    )


@router.post(
    "/logout",
    status_code=204,
    summary="Log out",
    description="Client-side logout. The access token is not revoked.",
)
def logout(_user: User = Depends(require_permission("view"))) -> None:
    return None


@router.post(
    "/change-password",
    status_code=204,
    summary="Change password",
    description=(
        "Replace the signed-in account's password and clear the forced-change flag. "
        "A wrong current password is a validation error, not an expired token."
    ),
)
def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> None:
    AuthService(session).change_password(
        user.id, body.current_password, body.new_password
    )
    return None
