from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.system import Notification


class NotificationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(
        self,
        user_id: int,
        *,
        is_read: bool | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Notification], int]:
        stmt = select(Notification).where(Notification.user_id == user_id)
        if is_read is not None:
            stmt = stmt.where(Notification.is_read.is_(is_read))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = (
            self.db.scalars(
                stmt.order_by(Notification.created_at.desc(), Notification.id.desc())
                .offset(offset)
                .limit(limit)
            )
            .all()
        )
        return items, total

    def count_unread(self, user_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return self.db.scalar(stmt) or 0

    def get_for_user(self, notification_id: int, user_id: int) -> Notification | None:
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return self.db.scalars(stmt).first()

    def mark_read(self, notification: Notification, read_at: datetime) -> None:
        notification.is_read = True
        notification.read_at = read_at

    def mark_all_read(self, user_id: int, read_at: datetime) -> None:
        self.db.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=read_at)
        )
