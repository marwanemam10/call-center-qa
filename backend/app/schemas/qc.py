"""QC review schemas (Phase 3)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.analysis import (
    AnalysisResultsBlock,
    EvaluationScoresBlock,
    QCReviewStatusLiteral,
)
from app.schemas.common import AgentInfo

QCStatusFilterLiteral = Literal[
    "open", "pending_review", "under_review", "reviewed", "all"
]
QCSortLiteral = Literal[
    "total_score",
    "-total_score",
    "started_at",
    "-started_at",
    "created_at",
    "-created_at",
]


class QCSummaryRead(BaseModel):
    total_low_score: int
    pending_review: int
    under_review: int
    reviewed: int
    open_count: int
    avg_low_score: float


class QCReviewerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str


class QCCallSummary(BaseModel):
    id: int
    call_code: str = Field(examples=["CALL-9048"])
    started_at: datetime
    business_date: date
    duration_seconds: int


class QCTicketSummary(BaseModel):
    id: int
    ticket_code: str = Field(examples=["TKT-9048"])
    category: str
    subcategory: str
    is_complaint: bool


class QCReviewListItem(BaseModel):
    id: int
    status: QCReviewStatusLiteral
    call: QCCallSummary
    agent: AgentInfo
    ticket: QCTicketSummary
    total_score: float | None = None
    reviewer: QCReviewerSummary | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class QCReviewDetail(BaseModel):
    id: int
    status: QCReviewStatusLiteral
    analysis_run_id: int
    call: QCCallSummary
    agent: AgentInfo
    ticket: QCTicketSummary
    results: AnalysisResultsBlock
    scores: EvaluationScoresBlock | None = None
    review_notes: str | None = None
    reviewer: QCReviewerSummary | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class QCReviewActionResponse(BaseModel):
    id: int
    status: QCReviewStatusLiteral
    reviewer: QCReviewerSummary | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None


class QCCompleteRequest(BaseModel):
    review_notes: str = Field(min_length=1)
