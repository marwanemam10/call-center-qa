from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supervisor
from app.schemas.call import CallRead
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse
from app.schemas.dashboard import (
    AnalysisTrendBucketRead,
    DashboardSummaryRead,
    EmployeeRankingRead,
    PeriodLiteral,
    QualityBucketRead,
    RankingOrderLiteral,
)
from app.services.dashboard_service import DashboardService

router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_dashboard_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(db)


@router.get("/summary", response_model=ApiResponse[DashboardSummaryRead])
def get_dashboard_summary(
    period: PeriodLiteral = Query("30d"),
    service: DashboardService = Depends(get_dashboard_service),
):
    return ApiResponse(data=service.get_summary(period))


@router.get("/analysis-trend", response_model=ApiResponse[list[AnalysisTrendBucketRead]])
def get_analysis_trend(
    period: PeriodLiteral = Query("30d"),
    service: DashboardService = Depends(get_dashboard_service),
):
    return ApiResponse(data=service.get_analysis_trend(period))


@router.get("/quality-distribution", response_model=ApiResponse[list[QualityBucketRead]])
def get_quality_distribution(
    period: PeriodLiteral = Query("30d"),
    service: DashboardService = Depends(get_dashboard_service),
):
    return ApiResponse(data=service.get_quality_distribution(period))


@router.get("/employee-ranking", response_model=ApiResponse[list[EmployeeRankingRead]])
def get_employee_ranking(
    period: PeriodLiteral = Query("30d"),
    search: str | None = Query(None),
    order: RankingOrderLiteral = Query("desc"),
    limit: int = Query(20, ge=1, le=100),
    service: DashboardService = Depends(get_dashboard_service),
):
    return ApiResponse(
        data=service.get_employee_ranking(
            period=period, search=search, order=order, limit=limit
        )
    )


@router.get("/recent-activity", response_model=ApiResponse[list[CallRead]])
def get_recent_activity(
    period: PeriodLiteral = Query("30d"),
    limit: int = Query(20, ge=1, le=100),
    service: DashboardService = Depends(get_dashboard_service),
):
    return ApiResponse(data=service.get_recent_activity(period=period, limit=limit))
