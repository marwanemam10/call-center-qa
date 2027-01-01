from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    Pagination,
    get_db,
    get_pagination,
    require_service_key,
    require_supervisor,
)
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.ticket import ResolutionStatusLiteral, TicketCreate, TicketRead
from app.services.ticket_service import TicketService

router = APIRouter(
    prefix="/tickets",
    tags=["tickets"],
    responses=COMMON_ERROR_RESPONSES,
)


def get_ticket_service(db: Session = Depends(get_db)) -> TicketService:
    return TicketService(db)


@router.get("", response_model=Page[TicketRead], dependencies=[Depends(require_supervisor)])
def list_tickets(
    category_id: int | None = Query(None),
    subcategory_id: int | None = Query(None),
    is_complaint: bool | None = Query(None),
    resolution_status: ResolutionStatusLiteral | None = Query(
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


@router.post(
    "",
    response_model=ApiResponse[TicketRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_service_key)],
)
def register_ticket(
    payload: TicketCreate,
    service: TicketService = Depends(get_ticket_service),
):
    """Register a ticket (used by the seed CLI and integrations)."""
    return ApiResponse(data=service.create_ticket(payload))


@router.get("/{ticket_id}", response_model=ApiResponse[TicketRead], dependencies=[Depends(require_supervisor)])
def get_ticket(
    ticket_id: int,
    service: TicketService = Depends(get_ticket_service),
):
    return ApiResponse(data=service.get_ticket(ticket_id))
