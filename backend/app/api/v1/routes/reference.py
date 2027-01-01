from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.reference import KpiRead, ShiftRead, TicketCategoryRead
from app.services.reference_service import ReferenceService

router = APIRouter(
    tags=["reference"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_reference_service(db: Session = Depends(get_db)) -> ReferenceService:
    return ReferenceService(db)


@router.get("/ticket-categories", response_model=ApiResponse[list[TicketCategoryRead]])
def list_ticket_categories(
    service: ReferenceService = Depends(get_reference_service),
):
    """All ticket categories with their subcategories (call types)."""
    return ApiResponse(data=service.list_ticket_categories())


@router.get("/shifts", response_model=Page[ShiftRead])
def list_shifts(
    date_from: date | None = Query(None, description="Business date, inclusive"),
    date_to: date | None = Query(None, description="Business date, inclusive"),
    pagination: Pagination = Depends(get_pagination),
    service: ReferenceService = Depends(get_reference_service),
):
    """Shifts starting within the date range, newest first."""
    return service.list_shifts(
        date_from=date_from, date_to=date_to, pagination=pagination
    )


@router.get("/kpis", response_model=Page[KpiRead])
def list_kpis(
    is_active: bool | None = Query(None, description="Filter by active status"),
    pagination: Pagination = Depends(get_pagination),
    service: ReferenceService = Depends(get_reference_service),
):
    """KPI definitions and weights."""
    return service.list_kpis(
        is_active=is_active,
        pagination=pagination,
    )