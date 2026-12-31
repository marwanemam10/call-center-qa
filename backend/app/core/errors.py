from typing import Any


def normalize_details(details: Any) -> list[Any]:
    """Always expose `error.details` as a list in API responses."""
    if details is None:
        return []
    if isinstance(details, list):
        return details
    if isinstance(details, tuple):
        return list(details)
    return [details]


class AppError(Exception):
    """Base class for all expected (handled) errors."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    default_message: str = "Something went wrong."
    headers: dict[str, str] | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: Any = None,
    ) -> None:
        self.message = message or self.default_message
        if code is not None:
            self.code = code.upper()  # per-instance override, e.g. "CALL_NOT_FOUND"
        self.details = normalize_details(details)
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"
    default_message = "Resource not found."


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"
    default_message = "The request conflicts with the current state of the resource."


class ValidationError(AppError):
    """Business-rule validation failure (not request-shape validation)."""

    status_code = 422
    code = "VALIDATION_ERROR"
    default_message = "The request is invalid."


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"
    default_message = "Authentication is required."
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"
    default_message = "You do not have permission to perform this action."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"
    default_message = "A required service is unavailable."