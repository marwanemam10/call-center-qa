from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.evaluation import KPI
from app.models.shift import Shift
from app.models.ticket import TicketCategory


class ReferenceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_categories(self) -> Sequence[TicketCategory]:
        stmt = (
            select(TicketCategory)
            .options(selectinload(TicketCategory.subcategories))
            .order_by(TicketCategory.name)
        )
        return self.db.scalars(stmt).all()

    def list_shifts(
        self,
        *,
        start_from: datetime | None,
        start_before: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Shift], int]:
        stmt = select(Shift)
        if start_from is not None:
            stmt = stmt.where(Shift.start_at >= start_from)
        if start_before is not None:
            stmt = stmt.where(Shift.start_at < start_before)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.db.scalars(
            stmt.order_by(Shift.start_at.desc()).offset(offset).limit(limit)
        ).all()
        return items, total

    def list_kpis(self, *, is_active: bool | None) -> Sequence[KPI]:
        stmt = select(KPI)
        if is_active is not None:
            stmt = stmt.where(KPI.is_active.is_(is_active))
        return self.db.scalars(stmt.order_by(KPI.id)).all()