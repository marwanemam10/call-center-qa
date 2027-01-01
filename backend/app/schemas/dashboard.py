from typing import Literal

from pydantic import BaseModel, Field

from app.core.dashboard_rules import TrendLiteral
from app.schemas.common import AgentInfo

PeriodLiteral = Literal["7d", "30d", "90d"]
RankingOrderLiteral = Literal["asc", "desc"]


class DashboardSummaryRead(BaseModel):
    total_calls: int = Field(ge=0)
    analyzed_calls: int = Field(ge=0)
    completion_rate: float
    pending_calls: int = Field(ge=0)
    processing_calls: int = Field(ge=0)
    avg_quality_score: float | None
    avg_quality_score_change: TrendLiteral
    low_score_calls: int = Field(ge=0)
    total_calls_change: int = Field(ge=0)


class AnalysisTrendBucketRead(BaseModel):
    label: str
    completed: int = Field(ge=0)
    pending: int = Field(ge=0)


class QualityBucketRead(BaseModel):
    label: str
    count: int = Field(ge=0)


class EmployeeRankingRead(BaseModel):
    rank: int = Field(ge=1)
    agent: AgentInfo
    evaluated_calls: int = Field(ge=1)
    avg_score: float
    trend: TrendLiteral
