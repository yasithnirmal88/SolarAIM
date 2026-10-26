"""Fixed permission matrix. Roles are not stored as a table of grants.

An unknown permission raises here. Route modules call ``require_permission``
at import, so a typo fails before the process serves traffic.
"""

from app.services.auth.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_OPERATOR,
    ROLE_VIEWER,
)

VIEW = "view"
ACKNOWLEDGE_ALERTS = "acknowledge_alerts"
RESOLVE_ALERTS = "resolve_alerts"
MANAGE_MAINTENANCE = "manage_maintenance"
TOGGLE_MONITORED = "toggle_monitored"
EDIT_CONFIGURATION = "edit_configuration"
RUN_OPERATIONS = "run_operations"
MANAGE_USERS = "manage_users"

PERMISSIONS = (
    VIEW,
    ACKNOWLEDGE_ALERTS,
    RESOLVE_ALERTS,
    MANAGE_MAINTENANCE,
    TOGGLE_MONITORED,
    EDIT_CONFIGURATION,
    RUN_OPERATIONS,
    MANAGE_USERS,
)

_ADMINISTRATOR = frozenset(PERMISSIONS)
_OPERATOR = frozenset(
    {
        VIEW,
        ACKNOWLEDGE_ALERTS,
        RESOLVE_ALERTS,
        MANAGE_MAINTENANCE,
        TOGGLE_MONITORED,
    }
)
_VIEWER = frozenset({VIEW})

_MATRIX: dict[str, frozenset[str]] = {
    ROLE_ADMINISTRATOR: _ADMINISTRATOR,
    ROLE_OPERATOR: _OPERATOR,
    ROLE_VIEWER: _VIEWER,
}


def permission_names(role: str) -> list[str]:
    """Permissions for one role, in matrix order."""
    granted = _MATRIX.get(role)
    if granted is None:
        return []
    return [name for name in PERMISSIONS if name in granted]


def role_has_permission(role: str, permission: str) -> bool:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission: {permission}")
    granted = _MATRIX.get(role)
    if granted is None:
        return False
    return permission in granted
