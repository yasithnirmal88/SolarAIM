"""Map domain and request failures onto the shared error envelope."""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.middleware import correlation_id_from_request
from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.services.assets.mapping import MappingConflictError

logger = logging.getLogger("solaraim.http")

_HTTP_ERRORS: dict[int, tuple[str, str]] = {
    400: ("validation_error", "validation error"),
    401: ("unauthenticated", "unauthenticated"),
    403: ("forbidden", "forbidden"),
    404: ("not_found", "not found"),
    409: ("invalid_transition", "invalid transition"),
}


def error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: Mapping[str, Any] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = dict(details)
    return JSONResponse(
        status_code=status_code,
        content={"error": error},
        headers={"X-Request-ID": correlation_id_from_request(request)},
    )


def internal_error_response(request: Request) -> JSONResponse:
    correlation_id = correlation_id_from_request(request)
    return error_response(
        request,
        status_code=500,
        code="internal",
        message="internal error",
        details={"correlation_id": correlation_id},
    )


async def domain_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    if isinstance(exc, NotFoundError):
        status_code, code, fallback = 404, "not_found", "not found"
    elif isinstance(exc, InvalidTransitionError):
        status_code, code, fallback = (
            409,
            "invalid_transition",
            "invalid transition",
        )
    elif isinstance(exc, ValidationError):
        status_code, code, fallback = 400, "validation_error", "validation error"
    elif isinstance(exc, MappingConflictError):
        status_code, code, fallback = 409, "conflict", "conflict"
    else:
        return internal_error_response(request)
    message = str(exc).strip() or fallback
    return error_response(
        request, status_code=status_code, code=code, message=message
    )


def _validation_details(exc: RequestValidationError) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    for error in exc.errors():
        loc = error.get("loc", ())
        errors.append(
            {
                "loc": [str(part) for part in loc],
                "msg": str(error.get("msg", "invalid")),
                "type": str(error.get("type", "value_error")),
            }
        )
    return {"errors": errors}


async def request_validation_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return internal_error_response(request)
    details = _validation_details(exc)
    return error_response(
        request,
        status_code=400,
        code="validation_error",
        message="validation error",
        details=details,
    )


async def http_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    if not isinstance(exc, HTTPException):
        return internal_error_response(request)
    if exc.status_code >= 500:
        logger.error(
            "http exception status=%s correlation_id=%s",
            exc.status_code,
            correlation_id_from_request(request),
        )
        return internal_error_response(request)
    code, fallback = _HTTP_ERRORS.get(
        exc.status_code, ("http_error", "request failed")
    )
    detail = exc.detail
    message = detail if isinstance(detail, str) and detail.strip() else fallback
    return error_response(
        request, status_code=exc.status_code, code=code, message=message
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logger.error(
        "unhandled error correlation_id=%s",
        correlation_id_from_request(request),
        exc_info=exc,
    )
    return internal_error_response(request)


def install_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(NotFoundError, domain_exception_handler)
    app.add_exception_handler(InvalidTransitionError, domain_exception_handler)
    app.add_exception_handler(ValidationError, domain_exception_handler)
    app.add_exception_handler(MappingConflictError, domain_exception_handler)
    app.add_exception_handler(RequestValidationError, request_validation_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
