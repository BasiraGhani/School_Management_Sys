"""Application errors and the handlers that render every error as the standard envelope.

Envelope (ARCHITECTURE.md §3):
    {"error": {"code": "...", "message": "...", "details": {...}}}
"""

import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")

FieldError = dict[str, str]


class AppError(Exception):
    """Base class for errors that map to an HTTP response with a stable `code`.

    By default the request's unit of work is rolled back. Pass `keep_changes=True` when the
    work done before the error must be saved anyway, e.g. counting a failed sign-in or
    revoking sessions after a reused refresh token (see `core.db.unit_of_work`).
    """

    status_code: int = HTTPStatus.BAD_REQUEST
    code: str = "bad_request"
    message: str = "Bad request."
    headers: Mapping[str, str] | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
        keep_changes: bool = False,
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        self.details: dict[str, Any] = details or {}
        self.keep_changes = keep_changes
        super().__init__(self.message)


class NotAuthenticated(AppError):
    status_code = HTTPStatus.UNAUTHORIZED
    code = "not_authenticated"
    message = "Authentication required."


class Forbidden(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "forbidden"
    message = "You do not have permission to do this."


class NotFound(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "not_found"
    message = "Resource not found."


class Conflict(AppError):
    """Business-rule conflict. Pass a specific `code`, e.g. `Conflict(code="section_full")`."""

    status_code = HTTPStatus.CONFLICT
    code = "conflict"
    message = "The request conflicts with the current state."


class TooManyRequests(AppError):
    """A rate limit was reached. `details.retry_after` and the `Retry-After` header give the
    number of seconds to wait."""

    status_code = HTTPStatus.TOO_MANY_REQUESTS
    code = "rate_limited"
    message = "Too many attempts. Try again later."

    def __init__(self, retry_after: int) -> None:
        super().__init__(details={"retry_after": retry_after})
        self.headers = {"Retry-After": str(retry_after)}


class ValidationFailed(AppError):
    """Field validation raised by a service, rendered like request validation errors."""

    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "validation_error"
    message = "Validation failed."

    def __init__(self, fields: Sequence[FieldError], message: str | None = None) -> None:
        super().__init__(message, details={"fields": list(fields)})


# Codes for errors raised by the framework itself (routing, method checks).
_HTTP_STATUS_CODES: dict[int, str] = {
    HTTPStatus.BAD_REQUEST: "bad_request",
    HTTPStatus.UNAUTHORIZED: "not_authenticated",
    HTTPStatus.FORBIDDEN: "forbidden",
    HTTPStatus.NOT_FOUND: "not_found",
    HTTPStatus.METHOD_NOT_ALLOWED: "method_not_allowed",
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def _field_name(loc: Sequence[int | str]) -> str:
    # Drop the location prefix ("body", "query", ...) so clients see the field path only.
    parts = list(loc[1:]) if len(loc) > 1 else list(loc)
    return ".".join(str(part) for part in parts)


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [{"field": _field_name(err["loc"]), "code": err["type"]} for err in exc.errors()]
    return error_response(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "validation_error",
        "Validation failed.",
        {"fields": fields},
    )


async def _http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _HTTP_STATUS_CODES.get(exc.status_code, "http_error")
    try:
        message = HTTPStatus(exc.status_code).phrase + "."
    except ValueError:
        message = "HTTP error."
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.exception("unhandled_error", extra={"request_id": request_id})
    headers = {"X-Request-ID": request_id} if request_id else None
    # Never include exception text or a stack trace in the response.
    return error_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "internal_error",
        "An unexpected error occurred.",
        headers=headers,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
