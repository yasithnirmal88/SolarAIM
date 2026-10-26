"""Permission matrix and the route sweep. The sweep does not open a database."""

import pytest
from fastapi.routing import APIRoute

from app.api.deps import require_permission
from app.core.config import get_settings
from app.main import create_app
from app.services.auth.permissions import (
    PERMISSIONS,
    permission_names,
    role_has_permission,
)
from app.services.auth.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_OPERATOR,
    ROLE_VIEWER,
)

_OPERATOR = {
    "view",
    "acknowledge_alerts",
    "resolve_alerts",
    "manage_maintenance",
    "toggle_monitored",
}
_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")
_EXEMPT = {
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
    ("POST", "/api/v1/auth/login"),
}


def test_every_role_matches_the_matrix() -> None:
    assert permission_names(ROLE_ADMINISTRATOR) == list(PERMISSIONS)
    assert set(permission_names(ROLE_OPERATOR)) == _OPERATOR
    assert permission_names(ROLE_VIEWER) == ["view"]
    assert permission_names("missing") == []
    for permission in PERMISSIONS:
        assert role_has_permission(ROLE_ADMINISTRATOR, permission) is True
        assert role_has_permission(ROLE_OPERATOR, permission) is (
            permission in _OPERATOR
        )
        assert role_has_permission(ROLE_VIEWER, permission) is (
            permission == "view"
        )
    assert role_has_permission("missing", "view") is False


def test_unknown_permission_raises_when_the_route_is_declared() -> None:
    with pytest.raises(ValueError, match="unknown permission"):
        require_permission("not_a_permission")


def test_every_route_declares_a_permission() -> None:
    development = _rows("development")
    test_env = _rows("test")

    assert ("POST", "/api/v1/operations/demo-scenario") not in development
    assert test_env[("POST", "/api/v1/operations/demo-scenario")] == (
        "run_operations"
    )
    assert development[("GET", "/api/v1/operations/source-health")] == "view"
    assert development[("GET", "/api/v1/operations/asset-mappings")] == (
        "run_operations"
    )
    assert development[("POST", "/api/v1/operations/test-notification")] == (
        "run_operations"
    )
    assert development[("GET", "/api/v1/alerts/{alert_id}/notifications")] == (
        "view"
    )
    assert development[("GET", "/api/v1/configuration/{category}")] == "view"
    assert development[("PUT", "/api/v1/configuration/{category}/{key}")] == (
        "edit_configuration"
    )
    assert development[("GET", "/api/v1/users")] == "manage_users"
    assert development[("POST", "/api/v1/users")] == "manage_users"
    assert development[("PATCH", "/api/v1/users/{user_id}")] == "manage_users"
    assert development[("POST", "/api/v1/users/{user_id}/reset-password")] == (
        "manage_users"
    )
    assert development[("POST", "/api/v1/auth/change-password")] == "view"
    assert ("POST", "/api/v1/auth/login") not in development
    assert ("GET", "/health/live") not in development

    lines = [
        f"{method} {path} {permission}"
        for (method, path), permission in sorted(development.items())
    ]
    print("\n".join(lines))


def _rows(app_env: str) -> dict[tuple[str, str], str]:
    settings = get_settings().model_copy(
        update={"app_env": app_env, "scheduler_enabled": False}
    )
    rows: dict[tuple[str, str], str] = {}
    missing: list[str] = []
    for path, route in _api_routes(create_app(settings=settings)):
        for method in sorted(route.methods):
            if method in {"HEAD", "OPTIONS"}:
                continue
            key = (method, path)
            if _is_exempt(key):
                continue
            permission = _declared(route)
            if permission is None:
                missing.append(f"{method} {path}")
                continue
            assert permission in PERMISSIONS
            rows[key] = permission
    assert missing == []
    return rows


def _api_routes(app: object) -> list[tuple[str, APIRoute]]:
    found: list[tuple[str, APIRoute]] = []
    for route in getattr(app, "routes", []):
        _collect(route, "", found)
    return found


def _collect(route: object, prefix: str, found: list[tuple[str, APIRoute]]) -> None:
    if isinstance(route, APIRoute):
        found.append((_join(prefix, route.path), route))
        return
    original = getattr(route, "original_router", None)
    if original is None:
        return
    include = getattr(route, "include_context", None)
    include_prefix = getattr(include, "prefix", "") or ""
    next_prefix = include_prefix or prefix
    for child in original.routes:
        _collect(child, next_prefix, found)


def _join(prefix: str, path: str) -> str:
    if prefix == "":
        return path
    return prefix.rstrip("/") + "/" + path.lstrip("/")


def _is_exempt(key: tuple[str, str]) -> bool:
    method, path = key
    if (method, path) in _EXEMPT:
        return True
    return path == "/openapi.json" or path.startswith(_EXEMPT_PREFIXES)


def _declared(route: APIRoute) -> str | None:
    return _walk(route.dependant)


def _walk(dependant: object) -> str | None:
    call = getattr(dependant, "call", None)
    name = getattr(call, "permission_name", None)
    if isinstance(name, str):
        return name
    for child in getattr(dependant, "dependencies", []):
        found = _walk(child)
        if found is not None:
            return found
    return None
