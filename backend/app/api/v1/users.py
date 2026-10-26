import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.user import User
from app.schemas.users import (
    ResetPasswordRequest,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.auth.admin import UserAccount, UserAdminService

router = APIRouter(prefix="/users", tags=["users"])


def _response(account: UserAccount) -> UserResponse:
    return UserResponse(
        id=account.id,
        username=account.username,
        email=account.email,
        active=account.active,
        role=account.role,
        must_change_password=account.must_change_password,
        receive_alert_emails=account.receive_alert_emails,
    )


@router.get(
    "",
    summary="List users",
    description="Return every account and its single role.",
)
def list_users(
    _user: User = Depends(require_permission("manage_users")),
    session: Session = Depends(get_app_session),
) -> list[UserResponse]:
    return [_response(account) for account in UserAdminService(session).list_users()]


@router.post(
    "",
    status_code=201,
    summary="Create a user",
    description=(
        "Create an account with one role. The password is temporary and "
        "must be changed on the next sign-in."
    ),
)
def create_user(
    body: UserCreateRequest,
    user: User = Depends(require_permission("manage_users")),
    session: Session = Depends(get_app_session),
) -> UserResponse:
    account = UserAdminService(session).create_user(
        user.id,
        body.username,
        body.password,
        body.email,
        body.role,
        body.receive_alert_emails,
    )
    return _response(account)


@router.patch(
    "/{user_id}",
    summary="Update a user",
    description=(
        "Change the role, the active flag, or the alert-email opt-in. "
        "A role change applies to new tokens. The current token keeps its "
        "role until it expires."
    ),
)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdateRequest,
    user: User = Depends(require_permission("manage_users")),
    session: Session = Depends(get_app_session),
) -> UserResponse:
    account = UserAdminService(session).update_user(
        user.id,
        user_id,
        body.role,
        body.active,
        body.receive_alert_emails,
    )
    return _response(account)


@router.post(
    "/{user_id}/reset-password",
    status_code=204,
    summary="Reset a password",
    description=(
        "Set a temporary password. The user must change it on the next sign-in."
    ),
)
def reset_password(
    user_id: uuid.UUID,
    body: ResetPasswordRequest,
    user: User = Depends(require_permission("manage_users")),
    session: Session = Depends(get_app_session),
) -> None:
    UserAdminService(session).reset_password(user.id, user_id, body.password)
