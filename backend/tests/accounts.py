"""Give a test account the role login needs. Integration tests truncate roles."""

import uuid

from sqlalchemy.orm import Session

from app.repositories.roles import RoleRepository
from app.services.auth.roles import ROLE_ADMINISTRATOR


def assign_role(
    session: Session, user_id: uuid.UUID, role: str = ROLE_ADMINISTRATOR
) -> None:
    RoleRepository(session).assign(user_id, role)
