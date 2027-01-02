"""QC review endpoints (Phase 3)."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.models.user import User
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.qc import (
    QCCompleteRequest,
    QCReviewActionResponse,
    QCReviewDetail,
    QCReviewListItem,
    QCSummaryRead,
    QCStatusFilterLiteral,
    QCSortLiteral,
)
from app.services.qc_service import QCService

router = APIRouter(
    prefix="/qc",
    tags=["qc"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_qc_service(db: Session = Depends(get_db)) -> QCService:
    return QCService(db)


@router.get("/summary", response_model=ApiResponse[QCSummaryRead])
def get_qc_summary(service: QCService = Depends(get_qc_service)):
    return ApiResponse(data=service.get_summary())


@router.get("/reviews", response_model=Page[QCReviewListItem])
def list_qc_reviews(
    status: QCStatusFilterLiteral | None = Query(
        "open",
        description="open (default), pending_review, under_review, reviewed, or all",
    ),
    call_search: str | None = Query(
        None, description="Call code or number (e.g. CALL-9048 or 9048)"
    ),
    agent: str | None = Query(
        None, description="Agent full name or employee code (EMP-<id>)"
    ),
    ticket_search: str | None = Query(
        None, description="Ticket code or number (e.g. TKT-9048 or 9048)"
    ),
    category_id: int | None = Query(None),
    date_from: date | None = Query(None, description="Call business date, inclusive"),
    date_to: date | None = Query(None, description="Call business date, inclusive"),
    sort: QCSortLiteral | None = Query(
        None,
        description="total_score, started_at, created_at (prefix with - for descending). Default -created_at",
    ),
    pagination: Pagination = Depends(get_pagination),
    service: QCService = Depends(get_qc_service),
):
    return service.list_reviews(
        status=status,
        call_search=call_search,
        agent=agent,
        ticket_search=ticket_search,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        pagination=pagination,
    )


@router.get("/reviews/{review_id}", response_model=ApiResponse[QCReviewDetail])
def get_qc_review(review_id: int, service: QCService = Depends(get_qc_service)):
    return ApiResponse(data=service.get_review(review_id))


@router.post(
    "/reviews/{review_id}/start", response_model=ApiResponse[QCReviewActionResponse]
)
def start_qc_review(
    review_id: int,
    user: User = Depends(require_supervisor),
    service: QCService = Depends(get_qc_service),
):
    return ApiResponse(data=service.start_review(review_id, reviewer_id=user.id))


@router.post(
    "/reviews/{review_id}/complete", response_model=ApiResponse[QCReviewActionResponse]
)
def complete_qc_review(
    review_id: int,
    payload: QCCompleteRequest,
    user: User = Depends(require_supervisor),
    service: QCService = Depends(get_qc_service),
):
    return ApiResponse(
        data=service.complete_review(review_id, reviewer_id=user.id, payload=payload)
    )
