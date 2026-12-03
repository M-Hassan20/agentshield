from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Canonical domain/API error mapped to {"error": {code, message, corrective_action, details}}."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        corrective_action: str,
        details: dict[str, Any] | list[Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.corrective_action = corrective_action
        self.details = details
        self.headers = headers


def error_envelope(
    *,
    code: str,
    message: str,
    corrective_action: str,
    details: Any = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "corrective_action": corrective_action,
            "details": details,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_envelope(
                code=exc.code,
                message=exc.message,
                corrective_action=exc.corrective_action,
                details=exc.details,
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors: list[dict[str, Any]] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            sanitized_errors.append(
                {
                    "field": loc or "body",
                    "type": err.get("type", "value_error"),
                    "reason": err.get("msg", "Invalid value"),
                }
            )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=error_envelope(
                code="validation_failed",
                message="Request payload or query parameters failed schema validation.",
                corrective_action="Inspect error.details for invalid or unknown fields and resubmit a valid request.",
                details=sanitized_errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: ("invalid_input", "Check request syntax and parameters before retrying."),
            401: ("unauthorized", "Sign in or supply a valid, non-revoked credential."),
            403: ("forbidden", "Include a valid X-CSRF-Token header and verify resource ownership."),
            404: ("not_found", "Verify the requested endpoint path and resource identifier."),
            405: ("method_not_allowed", "Use an HTTP method supported by this endpoint."),
            409: ("conflict", "Resolve the conflicting resource state before retrying."),
            413: ("batch_too_large", "Reduce the request payload size or batch item count and retry."),
            429: ("rate_limited", "Back off and retry after the rate-limit window resets."),
        }
        code, corrective = code_map.get(
            exc.status_code,
            ("http_error", "Review the HTTP status and adjust the request."),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_envelope(
                code=code,
                message=str(exc.detail),
                corrective_action=corrective,
                details=None,
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_envelope(
                code="internal_error",
                message="An unexpected server error occurred while processing the request.",
                corrective_action="Retry the request. If the issue persists, inspect server logs with the request_id.",
                details=None,
            ),
        )
