"""Schemas shared by every endpoint."""

from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorBody(BaseModel):
    code: str = Field(examples=["NOT_FOUND"])
    message: str = Field(examples=["Call 42 does not exist"])
    details: Any | None = None
    request_id: str = Field(examples=["9c1f2a7e-..."])


class ErrorResponse(BaseModel):
    """Standard error shape returned by all exception handlers."""

    error: ErrorBody


class Page(BaseModel, Generic[T]):
    """Standard paginated list response."""

    items: list[T]
    total: int = Field(ge=0, description="Total rows matching the filters")
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)

    @classmethod
    def create(
        cls, items: Sequence[T], total: int, page: int, page_size: int
    ) -> "Page[T]":
        return cls(
            items=list(items),
            total=total,
            page=page,
            page_size=page_size,
        )


COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "Unauthorized"},
    403: {"model": ErrorResponse, "description": "Forbidden"},
    404: {"model": ErrorResponse, "description": "Not found"},
    422: {"model": ErrorResponse, "description": "Validation error"},
}
