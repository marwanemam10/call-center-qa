from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import NotFoundError
from app.models.ticket import Ticket
from app.repositories.ticket_repository import TicketRepository
from app.schemas.common import Page
from app.schemas.ticket import TicketRead


def enum_str(value) -> str:
    """Return the plain string for an Enum member or a str."""
    return str(getattr(value, "value", value))


def to_ticket_read(ticket: Ticket) -> TicketRead:
    sub = ticket.subcategory
    return TicketRead(
        id=ticket.id,
        category_id=sub.category.id,
        category=sub.category.name,
        subcategory_id=sub.id,
        subcategory=sub.name,
        is_complaint=ticket.is_complaint,
        description=ticket.description,
        resolution_status=enum_str(ticket.resolution_status),
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


class TicketService:
    def __init__(self, db: Session) -> None:
        self.repo = TicketRepository(db)

    def list_tickets(
        self,
        *,
        category_id: int | None,
        subcategory_id: int | None,
        is_complaint: bool | None,
        resolution_status: str | None,
        pagination: Pagination,
    ) -> Page[TicketRead]:
        items, total = self.repo.list(
            category_id=category_id,
            subcategory_id=subcategory_id,
            is_complaint=is_complaint,
            resolution_status=resolution_status,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [to_ticket_read(t) for t in items],
            total,
            pagination.page,
            pagination.page_size,
        )

    def get_ticket(self, ticket_id: int) -> TicketRead:
        ticket = self.repo.get(ticket_id)
        if ticket is None:
            raise NotFoundError(
                f"Ticket {ticket_id} does not exist.", code="ticket_not_found"
            )
        return to_ticket_read(ticket)