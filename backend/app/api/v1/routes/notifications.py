from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.models.user import User
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.notification import NotificationRead, UnreadCountRead
from app.services.notification_service import NotificationService

router = APIRouter(
    prefix="/notifications",
    tags=["notifications"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


@router.get("", response_model=Page[NotificationRead])
def list_notifications(
    is_read: bool | None = Query(None),
    pagination: Pagination = Depends(get_pagination),
    user: User = Depends(require_supervisor),
    service: NotificationService = Depends(get_notification_service),
):
    return service.list_notifications(
        user_id=user.id, is_read=is_read, pagination=pagination
    )


@router.get("/unread-count", response_model=ApiResponse[UnreadCountRead])
def get_unread_count(
    user: User = Depends(require_supervisor),
    service: NotificationService = Depends(get_notification_service),
):
    return ApiResponse(data=service.get_unread_count(user_id=user.id))


@router.post("/read-all", response_model=ApiResponse[UnreadCountRead])
def mark_all_read(
    user: User = Depends(require_supervisor),
    service: NotificationService = Depends(get_notification_service),
):
    return ApiResponse(data=service.mark_all_read(user_id=user.id))


@router.post("/{notification_id}/read", response_model=ApiResponse[NotificationRead])
def mark_notification_read(
    notification_id: int,
    user: User = Depends(require_supervisor),
    service: NotificationService = Depends(get_notification_service),
):
    return ApiResponse(data=service.mark_read(notification_id=notification_id, user_id=user.id))
