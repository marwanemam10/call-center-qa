from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, Page
from app.schemas.selection import SelectionRead, SelectionRunCreate, SelectionRunRead
from app.services.selection_service import SelectionService

router = APIRouter(
    tags=["selections"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_selection_service(db: Session = Depends(get_db)) -> SelectionService:
    return SelectionService(db)


@router.post(
    "/selection-runs",
    response_model=SelectionRunRead,
    status_code=status.HTTP_201_CREATED,
)
def create_selection_run(
    payload: SelectionRunCreate,
    service: SelectionService = Depends(get_selection_service),
):
    """Run call selection for a closed shift (the scheduler does this automatically)."""
    return service.run_for_shift(
        payload.shift_id, payload.seed, payload.business_date
    )


@router.get("/selection-runs", response_model=Page[SelectionRunRead])
def list_selection_runs(
    shift_id: int | None = Query(None),
    business_date: date | None = Query(None),
    run_status: str | None = Query(None, alias="status"),
    pagination: Pagination = Depends(get_pagination),
    service: SelectionService = Depends(get_selection_service),
):
    return service.list_runs(
        shift_id=shift_id,
        business_date=business_date,
        status=run_status,
        pagination=pagination,
    )


@router.get("/selection-runs/{run_id}", response_model=SelectionRunRead)
def get_selection_run(
    run_id: int, service: SelectionService = Depends(get_selection_service)
):
    return service.get_run(run_id)


@router.get("/selections", response_model=Page[SelectionRead])
def list_selections(
    run_id: int | None = Query(None),
    shift_id: int | None = Query(None),
    business_date: date | None = Query(None),
    agent_id: int | None = Query(None),
    slot_type: str | None = Query(
        None, description="complaint, long, random, random_backfill or all_calls"
    ),
    pagination: Pagination = Depends(get_pagination),
    service: SelectionService = Depends(get_selection_service),
):
    return service.list_selections(
        run_id=run_id,
        shift_id=shift_id,
        business_date=business_date,
        agent_id=agent_id,
        slot_type=slot_type,
        pagination=pagination,
    )