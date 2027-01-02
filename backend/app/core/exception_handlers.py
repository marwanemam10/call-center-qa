"""Exception handlers: every API error leaves in the same envelope.

    {
      "success": false,
      "message": "...",
      "data": null,
      "meta": null,
      "error": {"code": "...", "details": [...], "request_id": "..."}
    }
"""

import logging
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError, normalize_details
from app.core.request_id import REQUEST_ID_HEADER, get_request_id

logger = logging.getLogger(__name__)

# Codes for framework-raised HTTP errors (unknown route, wrong method, ...)
_HTTP_STATUS_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
}


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build the /api/v1 error envelope.

    `extra` is a legacy escape hatch used only by the excluded /health/ready 503
    probe, which keeps its original top-level `checks` field.
    """
    request_id = get_request_id(request)
    if extra is not None:
        content: dict[str, Any] = {
            "error": {
                "code": code,
                "message": message,
                "details": jsonable_encoder(normalize_details(details)),
                "request_id": request_id,
            }
        }
        content.update(extra)
    else:
        content = {
            "success": False,
            "message": message,
            "data": None,
            "meta": None,
            "error": {
                "code": code,
                "details": jsonable_encoder(normalize_details(details)),
                "request_id": request_id,
            },
        }
    response = JSONResponse(
        status_code=status_code,
        content=content,
        headers=headers,
    )
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return _error_response(
        request,
        exc.status_code,
        exc.code,
        exc.message,
        exc.details,
        exc.headers,
    )


async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            "message": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    return _error_response(
        request, 422, "VALIDATION_ERROR", "Request validation failed.", details
    )


async def pydantic_validation_handler(
    request: Request, exc: PydanticValidationError
) -> JSONResponse:
    """Pydantic errors raised directly inside handlers must not become 500s."""
    details = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            "message": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    return _error_response(
        request, 422, "VALIDATION_ERROR", "Request validation failed.", details
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "HTTP error."
    return _error_response(
        request,
        exc.status_code,
        code,
        message,
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full traceback goes to the logs only; the client gets a generic message.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error_response(
        request, 500, "INTERNAL_ERROR", "An unexpected error occurred."
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, request_validation_handler)
    app.add_exception_handler(PydanticValidationError, pydantic_validation_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)