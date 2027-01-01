from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.selection import (
    SelectionRead,
    SelectionRunRead,
    SelectionRunStatusLiteral,
)
from app.services.selection_service import SelectionService

router = APIRouter(
    tags=["selections"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_selection_service(db: Session = Depends(get_db)) -> SelectionService:
    return SelectionService(db)


@router.get("/selection-runs", response_model=Page[SelectionRunRead])
def list_selection_runs(
    shift_id: int | None = Query(None),
    business_date: date | None = Query(None),
    date_from: date | None = Query(None, description="Inclusive business-date lower bound"),
    date_to: date | None = Query(None, description="Inclusive business-date upper bound"),
    run_status: SelectionRunStatusLiteral | None = Query(None, alias="status"),
    pagination: Pagination = Depends(get_pagination),
    service: SelectionService = Depends(get_selection_service),
):
    return service.list_runs(
        shift_id=shift_id,
        business_date=business_date,
        date_from=date_from,
        date_to=date_to,
        status=run_status,
        pagination=pagination,
    )


@router.get("/selection-runs/{run_id}", response_model=ApiResponse[SelectionRunRead])
def get_selection_run(
    run_id: int, service: SelectionService = Depends(get_selection_service)
):
    return ApiResponse(data=service.get_run(run_id))


@router.get("/selections", response_model=Page[SelectionRead])
def list_selections(
    selection_run_id: int | None = Query(None),
    shift_id: int | None = Query(None),
    business_date: date | None = Query(None),
    date_from: date | None = Query(None, description="Inclusive business-date lower bound"),
    date_to: date | None = Query(None, description="Inclusive business-date upper bound"),
    agent_id: int | None = Query(None),
    slot_type: str | None = Query(
        None, description="complaint, long, random, random_backfill or all_calls"
    ),
    pagination: Pagination = Depends(get_pagination),
    service: SelectionService = Depends(get_selection_service),
):
    return service.list_selections(
        selection_run_id=selection_run_id,
        shift_id=shift_id,
        business_date=business_date,
        date_from=date_from,
        date_to=date_to,
        agent_id=agent_id,
        slot_type=slot_type,
        pagination=pagination,
    )
