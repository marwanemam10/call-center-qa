from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.user import RoleLiteral, UserRead
from app.services.user_service import UserService

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


@router.get("", response_model=Page[UserRead])
def list_users(
    role: RoleLiteral | None = Query(None, description="agent or supervisor"),
    is_active: bool | None = Query(None),
    search: str | None = Query(None, description="Name, email, numeric id or EMP-<id>"),
    sort: str | None = Query(None, description="full_name, email, id (prefix - for desc)"),
    pagination: Pagination = Depends(get_pagination),
    service: UserService = Depends(get_user_service),
):
    return service.list_users(
        role=role,
        is_active=is_active,
        search=search,
        sort=sort,
        pagination=pagination,
    )


@router.get("/{user_id}", response_model=ApiResponse[UserRead])
def get_user(user_id: int, service: UserService = Depends(get_user_service)):
    return ApiResponse(data=service.get_user(user_id))
