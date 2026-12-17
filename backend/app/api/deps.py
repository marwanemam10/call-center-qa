"""Shared FastAPI dependencies.

Usage in a route:

    @router.get("", response_model=Page[CallRead])
    def list_calls(
        db: Session = Depends(get_db),
        pagination: Pagination = Depends(get_pagination),
        user: User = Depends(require_supervisor),
    ): ...
"""

from dataclasses import dataclass

from fastapi import Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, UnauthorizedError
from app.db.session import get_db
from app.models.user import User

__all__ = [
    "get_db",
    "Pagination",
    "get_pagination",
    "get_current_user",
    "require_supervisor",
]

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# --------------------------------------------------------------------------
# Pagination
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


def get_pagination(
    page: int = Query(1, ge=1, description="Page number, starting at 1"),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="Items per page"
    ),
) -> Pagination:
    return Pagination(page=page, page_size=page_size)


# --------------------------------------------------------------------------
# Auth  (STUB: replace get_current_user when the real JWT auth is merged)
# --------------------------------------------------------------------------
def get_current_user(db: Session = Depends(get_db)) -> User:
    """TEMPORARY STUB.

    Returns the first active supervisor so routes can be built and tested
    before real authentication exists. Seed at least one supervisor first.

    TODO: replace the body with JWT validation (decode access token, load the
    user, raise UnauthorizedError if invalid). Keep the signature so no route
    has to change.

    NOTE: if `User.role` is a SQLAlchemy Enum column, compare with your enum
    member (e.g. UserRole.SUPERVISOR) instead of the plain string below.
    """
    user = db.scalars(
        select(User)
        .where(User.role == "supervisor", User.is_active.is_(True))
        .order_by(User.id)
        .limit(1)
    ).first()
    if user is None:
        raise UnauthorizedError(
            "No active supervisor found. Run the seed script first.",
            code="no_supervisor_seeded",
        )
    return user


def require_supervisor(user: User = Depends(get_current_user)) -> User:
    """Allow only supervisors (the only role in v1)."""
    role = getattr(user.role, "value", user.role)
    if str(role) != "supervisor":
        raise ForbiddenError("Supervisor role required.", code="supervisor_required")
    return user
