"""Correlation id and one access log line per request."""

import logging
import re
import time
import uuid
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("solaraim.http")

# A single header token: no whitespace, no control characters, bounded length.
_REQUEST_ID_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def resolve_correlation_id(header_value: str | None) -> str:
    if header_value is not None and _REQUEST_ID_TOKEN.fullmatch(header_value):
        return header_value
    return str(uuid.uuid4())


def correlation_id_from_request(request: Request) -> str:
    state = request.scope.get("state")
    if isinstance(state, dict):
        value = state.get("correlation_id")
        if isinstance(value, str) and _REQUEST_ID_TOKEN.fullmatch(value):
            return value
    return str(uuid.uuid4())


def _request_state(scope: Scope) -> dict[str, Any]:
    state = scope.get("state")
    if isinstance(state, dict):
        return state
    state = {}
    scope["state"] = state
    return state


def _user_id(state: dict[str, Any]) -> str:
    user_id = state.get("user_id")
    if isinstance(user_id, str) and user_id:
        return user_id
    return "-"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        correlation_id = resolve_correlation_id(headers.get("x-request-id"))
        state = _request_state(scope)
        state["correlation_id"] = correlation_id
        status_code = 500
        started = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "method=%s path=%s status=%s duration_ms=%.1f "
                "user_id=%s correlation_id=%s",
                scope.get("method", "-"),
                scope.get("path", "-"),
                status_code,
                duration_ms,
                _user_id(state),
                correlation_id,
            )
