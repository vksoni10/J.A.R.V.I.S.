"""Application exceptions and the handlers that turn them into JSON errors."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.monitoring.logger import get_request_id

logger = logging.getLogger(__name__)


class JarvisError(Exception):
    """Base class for errors we raise on purpose. Subclasses set the HTTP status and code."""

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "An internal error occurred."
    headers: dict[str, str] | None = None  # extra HTTP headers to send with the error

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


class ConfigError(JarvisError):
    code = "config_error"
    default_message = "Invalid configuration."


class AuthenticationError(JarvisError):
    status_code = 401
    code = "authentication_required"
    default_message = "Authentication is required."
    headers = {"WWW-Authenticate": "Bearer"}


class PermissionDeniedError(JarvisError):
    status_code = 403
    code = "permission_denied"
    default_message = "You do not have permission to do that."


class InvalidInputError(JarvisError):
    status_code = 422
    code = "invalid_input"
    default_message = "The input is not valid."


class NotFoundError(JarvisError):
    status_code = 404
    code = "not_found"
    default_message = "The requested item was not found."


class ConflictError(JarvisError):
    status_code = 409
    code = "conflict"
    default_message = "The request conflicts with the current state."


class TooManyRequestsError(JarvisError):
    status_code = 429
    code = "too_many_requests"
    default_message = "Too many attempts. Please try again later."

    def __init__(self, message: str | None = None, *, retry_after: int = 60) -> None:
        super().__init__(message)
        self.headers = {"Retry-After": str(retry_after)}


class ServiceUnavailableError(JarvisError):
    status_code = 503
    code = "service_unavailable"
    default_message = "A required service is unavailable."


class ResourceLimitError(ServiceUnavailableError):
    code = "resource_limit"


class OllamaUnavailableError(ServiceUnavailableError):
    code = "llm_unavailable"

    def __init__(self, base_url: str) -> None:
        super().__init__(f"Cannot reach Ollama at {base_url}. Start the Ollama app and try again.")


class ModelNotFoundError(NotFoundError):
    code = "model_not_found"

    def __init__(self, model: str) -> None:
        super().__init__(
            f"The model '{model}' is not installed. Install it with: ollama pull {model}",
            details={"model": model},
        )


class LlmError(JarvisError):
    status_code = 502
    code = "llm_error"
    default_message = "The language model returned an error."


class LlmTimeoutError(JarvisError):
    status_code = 504
    code = "llm_timeout"
    default_message = "The language model took too long to respond."


class LlmOutputError(JarvisError):
    status_code = 502
    code = "llm_invalid_output"
    default_message = "The language model did not return usable output."


def build_error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: Any = None,
    headers: dict[str, str] | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    """The one JSON shape every error uses."""
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id or get_request_id(),
    }
    if details:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error}, headers=headers)


async def _jarvis_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, JarvisError):
        raise exc
    if exc.status_code >= 500:
        logger.error("%s: %s", exc.code, exc.message, exc_info=exc)
    else:
        logger.info("%s: %s", exc.code, exc.message)
    return build_error_response(
        exc.status_code, exc.code, exc.message, details=exc.details, headers=exc.headers
    )


async def _http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    headers = dict(exc.headers) if exc.headers else None
    return build_error_response(
        exc.status_code, f"http_{exc.status_code}", message, headers=headers
    )


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    # Report where and why, but never echo the submitted values back.
    details = [
        {"location": [str(p) for p in e["loc"]], "message": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return build_error_response(
        422, "validation_error", "The request data is not valid.", details=details
    )


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error during %s %s", request.method, request.url.path, exc_info=exc)
    return build_error_response(500, "internal_error", "An internal error occurred.")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(JarvisError, _jarvis_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
