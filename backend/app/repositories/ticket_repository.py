from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.ticket import Ticket, TicketSubcategory


def _with_category():
    return joinedload(Ticket.subcategory).joinedload(TicketSubcategory.category)


class TicketRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, ticket_id: int) -> Ticket | None:
        stmt = select(Ticket).options(_with_category()).where(Ticket.id == ticket_id)
        return self.db.scalars(stmt).first()

    def get_subcategory(self, subcategory_id: int) -> TicketSubcategory | None:
        stmt = (
            select(TicketSubcategory)
            .options(joinedload(TicketSubcategory.category))
            .where(TicketSubcategory.id == subcategory_id)
        )
        return self.db.scalars(stmt).first()

    def add(self, ticket: Ticket) -> None:
        self.db.add(ticket)

    def list(
        self,
        *,
        category_id: int | None,
        subcategory_id: int | None,
        is_complaint: bool | None,
        resolution_status: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Ticket], int]:
        stmt = select(Ticket).join(
            TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id
        )
        if category_id is not None:
            stmt = stmt.where(TicketSubcategory.category_id == category_id)
        if subcategory_id is not None:
            stmt = stmt.where(Ticket.subcategory_id == subcategory_id)
        if is_complaint is not None:
            stmt = stmt.where(Ticket.is_complaint.is_(is_complaint))
        if resolution_status is not None:
            stmt = stmt.where(Ticket.resolution_status == resolution_status)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.db.scalars(
            stmt.options(_with_category())
            .order_by(Ticket.created_at.desc(), Ticket.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return items, total