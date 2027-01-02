from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import NotFoundError
from app.core.time import utc_now
from app.models.system import Notification
from app.repositories.notification_repository import NotificationRepository
from app.schemas.common import Page
from app.schemas.notification import NotificationRead, UnreadCountRead


class NotificationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = NotificationRepository(db)

    def list_notifications(
        self, *, user_id: int, is_read: bool | None, pagination: Pagination
    ) -> Page[NotificationRead]:
        rows, total = self.repo.list_for_user(
            user_id,
            is_read=is_read,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [NotificationRead.model_validate(row) for row in rows],
            total,
            pagination.page,
            pagination.page_size,
        )

    def get_unread_count(self, *, user_id: int) -> UnreadCountRead:
        return UnreadCountRead(unread_count=self.repo.count_unread(user_id))

    def mark_read(self, *, notification_id: int, user_id: int) -> NotificationRead:
        notification = self.repo.get_for_user(notification_id, user_id)
        if notification is None:
            raise NotFoundError(
                f"Notification {notification_id} does not exist.",
                code="NOTIFICATION_NOT_FOUND",
            )
        if not notification.is_read:
            self.repo.mark_read(notification, utc_now())
            self.db.commit()
        return NotificationRead.model_validate(notification)

    def mark_all_read(self, *, user_id: int) -> UnreadCountRead:
        self.repo.mark_all_read(user_id, utc_now())
        self.db.commit()
        return UnreadCountRead(unread_count=0)
