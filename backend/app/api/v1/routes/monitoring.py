from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supervisor
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse
from app.schemas.monitoring import (
    ActiveRunRead,
    ActivityLogRead,
    MonitoringSummaryRead,
    PipelineStageRead,
    QueueItemRead,
)
from app.services.monitoring_service import MonitoringService, list_pipeline_stages

router = APIRouter(
    prefix="/monitoring",
    tags=["monitoring"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_monitoring_service(db: Session = Depends(get_db)) -> MonitoringService:
    return MonitoringService(db)


@router.get("/pipeline-stages", response_model=ApiResponse[list[PipelineStageRead]])
def get_pipeline_stages():
    """Code-defined pipeline stages in order (no database query)."""
    return ApiResponse(data=list_pipeline_stages())


@router.get("/summary", response_model=ApiResponse[MonitoringSummaryRead])
def get_monitoring_summary(service: MonitoringService = Depends(get_monitoring_service)):
    return ApiResponse(data=service.get_summary())


@router.get("/active-run", response_model=ApiResponse[ActiveRunRead | None])
def get_active_run(service: MonitoringService = Depends(get_monitoring_service)):
    return ApiResponse(data=service.get_active_run())


@router.get("/queue", response_model=ApiResponse[list[QueueItemRead]])
def get_queue(
    limit: int = Query(20, ge=1, le=100),
    service: MonitoringService = Depends(get_monitoring_service),
):
    return ApiResponse(data=service.get_queue(limit=limit))


@router.get("/activity-logs", response_model=ApiResponse[list[ActivityLogRead]])
def get_activity_logs(
    analysis_run_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    service: MonitoringService = Depends(get_monitoring_service),
):
    return ApiResponse(data=service.get_activity_logs(analysis_run_id=analysis_run_id, limit=limit))
