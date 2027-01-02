"""Shared FastAPI dependencies.

Usage in a route:

    @router.get("", response_model=Page[UserRead])
    def list_users(
        db: Session = Depends(get_db),
        pagination: Pagination = Depends(get_pagination),
        user: User = Depends(require_supervisor),
    ): ...
"""

from dataclasses import dataclass

from fastapi import Depends, Header, Query
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token, verify_service_key
from app.db.session import get_db
from app.models.user import User

__all__ = [
    "get_db",
    "Pagination",
    "get_pagination",
    "get_current_user",
    "require_supervisor",
    "require_service_key",
]

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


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
# Auth
# --------------------------------------------------------------------------
def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate the Bearer JWT and load the active user."""
    if not token:
        raise UnauthorizedError("Authentication is required.")
    user_id = decode_access_token(token)
    user = db.get(User, user_id)
    if user is None:
        raise UnauthorizedError("User not found.")
    if not user.is_active:
        raise ForbiddenError("User account is inactive.")
    return user


def require_supervisor(user: User = Depends(get_current_user)) -> User:
    """Allow only supervisors (the only interactive role in v1)."""
    role = getattr(user.role, "value", user.role)
    if str(role) != "supervisor":
        raise ForbiddenError("Supervisor role required.")
    return user


def require_service_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Protect ingestion endpoints with the service key from the environment."""
    if not verify_service_key(x_api_key):
        raise UnauthorizedError("Invalid or missing service API key.")
