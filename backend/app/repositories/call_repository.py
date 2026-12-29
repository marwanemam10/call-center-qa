from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.time import local_time_of, time_in_shift_window
from app.models.call import Call
from app.models.shift import Shift
from app.models.ticket import Ticket, TicketSubcategory
from app.models.user import User


def _call_options():
    return (
        joinedload(Call.agent),
        joinedload(Call.ticket)
        .joinedload(Ticket.subcategory)
        .joinedload(TicketSubcategory.category),
    )


class CallRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- reads -----------------------------------------------------------
    def get(self, call_id: int) -> Call | None:
        stmt = select(Call).options(*_call_options()).where(Call.id == call_id)
        return self.db.scalars(stmt).first()

    def list(
        self,
        *,
        agent_id: int | None,
        shift_id: int | None,
        category_id: int | None,
        subcategory_id: int | None,
        is_complaint: bool | None,
        date_from: date | None,
        date_to: date | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Call], int]:
        stmt = (
            select(Call)
            .join(Ticket, Call.ticket_id == Ticket.id)
            .join(TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id)
        )
        if agent_id is not None:
            stmt = stmt.where(Call.agent_id == agent_id)
        if shift_id is not None:
            stmt = stmt.where(Call.shift_id == shift_id)
        if category_id is not None:
            stmt = stmt.where(TicketSubcategory.category_id == category_id)
        if subcategory_id is not None:
            stmt = stmt.where(Ticket.subcategory_id == subcategory_id)
        if is_complaint is not None:
            stmt = stmt.where(Ticket.is_complaint.is_(is_complaint))
        if date_from is not None:
            stmt = stmt.where(Call.business_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Call.business_date <= date_to)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.db.scalars(
            stmt.options(*_call_options())
            .order_by(Call.started_at.desc(), Call.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return items, total

    # ---- lookups used when registering a call -----------------------------
    def get_user(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def find_shift_containing(self, moment: datetime) -> Shift | None:
        local_t = local_time_of(moment)
        shifts = self.db.scalars(select(Shift).order_by(Shift.id)).all()
        return next(
            (s for s in shifts if time_in_shift_window(s.start_at, s.end_at, local_t)),
            None,
        )

    def storage_uri_exists(self, storage_uri: str) -> bool:
        stmt = select(func.count()).select_from(Call).where(Call.storage_uri == storage_uri)
        return (self.db.scalar(stmt) or 0) > 0

    # ---- writes ----------------------------------------------------------
    def add(self, call: Call) -> Call:
        self.db.add(call)
        self.db.flush()
        return call