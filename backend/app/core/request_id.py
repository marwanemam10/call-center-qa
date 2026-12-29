"""Attach a unique request id to every response and error body."""

import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"


def get_request_id(request: Request) -> str:
    """Return the id assigned to this request (or a fresh one as a fallback)."""
    request_id = getattr(request.state, "request_id", None)
    if not request_id:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
    return request_id


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Generate an X-Request-ID per request, including on unhandled errors."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request.state.request_id = str(uuid.uuid4())
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 -> formatted by our 500 handler
            from app.core.exception_handlers import unhandled_exception_handler

            response = await unhandled_exception_handler(request, exc)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response
