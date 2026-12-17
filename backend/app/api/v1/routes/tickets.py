from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, Page
from app.schemas.ticket import TicketRead
from app.services.ticket_service import TicketService

router = APIRouter(
    prefix="/tickets",
    tags=["tickets"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_ticket_service(db: Session = Depends(get_db)) -> TicketService:
    return TicketService(db)


@router.get("", response_model=Page[TicketRead])
def list_tickets(
    category_id: int | None = Query(None),
    subcategory_id: int | None = Query(None),
    is_complaint: bool | None = Query(None),
    resolution_status: str | None = Query(
        None, description="open, resolved or escalated"
    ),
    pagination: Pagination = Depends(get_pagination),
    service: TicketService = Depends(get_ticket_service),
):
    return service.list_tickets(
        category_id=category_id,
        subcategory_id=subcategory_id,
        is_complaint=is_complaint,
        resolution_status=resolution_status,
        pagination=pagination,
    )


@router.get("/{ticket_id}", response_model=TicketRead)
def get_ticket(
    ticket_id: int,
    service: TicketService = Depends(get_ticket_service),
):
    return service.get_ticket(ticket_id)