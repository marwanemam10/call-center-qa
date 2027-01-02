from datetime import datetime
from typing import Literal, Any, Literal
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.call import AgentSummary

AnalysisRunStatusLiteral = Literal["pending", "processing", "completed", "failed"]
SentimentLiteral = Literal["positive", "neutral", "negative"]
TicketValidationStatusLiteral = Literal["consistent", "inconsistent", "needs_review"]
QCReviewStatusLiteral = Literal["pending_review", "under_review", "reviewed"]
PipelineStageStatusLiteral = Literal["waiting", "running", "completed", "failed"]



class CallCodeRef(BaseModel):
    id: int
    call_code: str = Field(examples=["CALL-9064"])


class ComplianceResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    is_compliant: bool
    explanation: str


class TicketValidationResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: TicketValidationStatusLiteral
    details: dict[str, Any]
    explanation: str


class SentimentResultRead(BaseModel):
    """Call-level final sentiment output (separate from utterance-level sentiment)."""

    model_config = ConfigDict(from_attributes=True)

    sentiment: SentimentLiteral = Field(examples=["positive", "neutral", "negative"])
    customer_satisfied: bool
    complaint_detected: bool
    complaint_summary: str | None
    explanation: str


class SupervisorResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    final_explanation: str


class AnalysisResultsBlock(BaseModel):
    """Result blocks are null until their agent has finished."""

    compliance: ComplianceResultRead | None = None
    ticket_validation: TicketValidationResultRead | None = None
    sentiment: SentimentResultRead | None = None
    supervisor: SupervisorResultRead | None = None


class KPIScoreRead(BaseModel):
    kpi_id: int
    name: str
    score: float
    weight_used: float


class EvaluationScoresBlock(BaseModel):
    total_score: float
    kpis: list[KPIScoreRead]


class QCReviewRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: QCReviewStatusLiteral


class AnalysisRunRead(BaseModel):
    """Full analysis run (GET /analysis-runs/{id} and GET /calls/{id}/analysis)."""

    id: int
    call: CallCodeRef
    attempt: int
    status: AnalysisRunStatusLiteral
    current_stage_key: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    error_message: str | None
    results: AnalysisResultsBlock
    scores: EvaluationScoresBlock | None
    qc_review: QCReviewRef | None


class AnalysisRunListItem(BaseModel):
    id: int
    call: CallCodeRef
    agent: AgentSummary
    attempt: int
    status: AnalysisRunStatusLiteral
    current_stage_key: str | None
    total_score: float | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    error_message: str | None


class PipelineStageStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stage_key: str
    name: str
    group: str
    status: PipelineStageStatusLiteral = Field(
        description="waiting, running, completed or failed"
    )
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    message: str | None
