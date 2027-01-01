from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_db, get_pagination, require_supervisor
from app.schemas.analysis import (
    AnalysisRunListItem,
    AnalysisRunRead,
    AnalysisRunStatusLiteral,
    PipelineStageStatusRead,
)
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.services.analysis_service import AnalysisService

router = APIRouter(
    prefix="/analysis-runs",
    tags=["analysis"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_analysis_service(db: Session = Depends(get_db)) -> AnalysisService:
    return AnalysisService(db)


@router.get("", response_model=Page[AnalysisRunListItem])
def list_analysis_runs(
    status: AnalysisRunStatusLiteral | None = Query(
        None, description="pending, processing, completed or failed"
    ),
    call_id: int | None = Query(None),
    agent_id: int | None = Query(None),
    date_from: date | None = Query(
        None, description="Run creation date (business timezone), inclusive"
    ),
    date_to: date | None = Query(
        None, description="Run creation date (business timezone), inclusive"
    ),
    sort: str | None = Query(
        None, description="created_at or -created_at (default -created_at)"
    ),
    pagination: Pagination = Depends(get_pagination),
    service: AnalysisService = Depends(get_analysis_service),
):
    return service.list_runs(
        status=status,
        call_id=call_id,
        agent_id=agent_id,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        pagination=pagination,
    )


@router.get("/{run_id}", response_model=ApiResponse[AnalysisRunRead])
def get_analysis_run(
    run_id: int, service: AnalysisService = Depends(get_analysis_service)
):
    """Full run with agent result blocks, KPI scores and QC review reference."""
    return ApiResponse(data=service.get_run(run_id))


@router.get(
    "/{run_id}/stages", response_model=ApiResponse[list[PipelineStageStatusRead]]
)
def get_analysis_run_stages(
    run_id: int, service: AnalysisService = Depends(get_analysis_service)
):
    """All code-defined pipeline stages in order; stages with no event are waiting."""
    return ApiResponse(data=service.get_run_stages(run_id))
