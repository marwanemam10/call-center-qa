"""Schemas shared by every endpoint."""

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from app.models.user import User

T = TypeVar("T")


class ErrorBody(BaseModel):
    code: str = Field(examples=["NOT_FOUND"])
    details: list[Any] = Field(default_factory=list)
    request_id: str = Field(examples=["9c1f2a7e-..."])


class ErrorResponse(BaseModel):
    """Standard error shape returned by all /api/v1 exception handlers."""

    success: bool = False
    message: str = Field(examples=["Resource not found"])
    data: None = None
    meta: None = None
    error: ErrorBody


class AgentInfo(BaseModel):
    """Agent identity used by monitoring and dashboard responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_code: str
    full_name: str

    @classmethod
    def from_identity(cls, user_id: int, full_name: str) -> "AgentInfo":
        return cls(
            id=user_id,
            employee_code=f"EMP-{user_id}",
            full_name=full_name,
        )

    @classmethod
    def from_user(cls, user: "User") -> "AgentInfo":
        return cls.from_identity(user.id, user.full_name)


class PaginationMeta(BaseModel):
    page: int = Field(ge=1)
    limit: int = Field(ge=1)
    totalItems: int = Field(ge=0)
    totalPages: int = Field(ge=0)


class ApiResponse(BaseModel, Generic[T]):
    """Standard success envelope for /api/v1 endpoints."""

    success: bool = True
    message: str = "Operation completed successfully"
    data: T
    meta: PaginationMeta | None = None


class Page(ApiResponse[list[T]], Generic[T]):
    """Paginated success response (data=list, meta=pagination)."""

    @classmethod
    def create(
        cls, items: Sequence[T], total: int, page: int, page_size: int
    ) -> "Page[T]":
        total_pages = (total + page_size - 1) // page_size if total > 0 else 0
        return cls(
            data=list(items),
            meta=PaginationMeta(
                page=page,
                limit=page_size,
                totalItems=total,
                totalPages=total_pages,
            ),
        )


COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "Bad request"},
    401: {"model": ErrorResponse, "description": "Unauthorized"},
    403: {"model": ErrorResponse, "description": "Forbidden"},
    404: {"model": ErrorResponse, "description": "Not found"},
    405: {"model": ErrorResponse, "description": "Method not allowed"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}
