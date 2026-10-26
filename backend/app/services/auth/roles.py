"""Fixed role names. The ids are stable so the migration and the app agree."""

import uuid

from sqlalchemy.orm import Session

ROLE_ADMINISTRATOR = "Administrator"
ROLE_OPERATOR = "Operator"
ROLE_VIEWER = "Viewer"
ROLE_NAMES = (ROLE_ADMINISTRATOR, ROLE_OPERATOR, ROLE_VIEWER)

_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://solaraim.local/roles")


def role_id(name: str) -> uuid.UUID:
    if name not in ROLE_NAMES:
        raise ValueError(f"unknown role: {name}")
    return uuid.uuid5(_NAMESPACE, name)


def ensure_fixed_roles(session: Session) -> None:
    """Insert Administrator, Operator, and Viewer when they are missing."""
    from app.models.application.role import Role
    from app.repositories.roles import RoleRepository

    repository = RoleRepository(session)
    for name in ROLE_NAMES:
        if repository.get_by_name(name) is None:
            repository.add(Role(id=role_id(name), name=name))
