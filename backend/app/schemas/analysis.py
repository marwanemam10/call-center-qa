from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.call import AgentSummary


class CallCodeRef(BaseModel):
    id: int
    call_code: str = Field(examples=["CALL-9064"])


class ComplianceResultRead(BaseModel):
    is_compliant: bool
    explanation: str


class TicketValidationResultRead(BaseModel):
    is_ticket_consistent: bool
    explanation: str


class SentimentResultRead(BaseModel):
    sentiment: str = Field(examples=["positive", "neutral", "negative"])
    customer_satisfied: bool
    complaint_detected: bool
    complaint_summary: str | None
    explanation: str


class SupervisorResultRead(BaseModel):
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
    id: int
    status: str


class AnalysisRunRead(BaseModel):
    """Full analysis run (GET /analysis-runs/{id} and GET /calls/{id}/analysis)."""

    id: int
    call: CallCodeRef
    attempt: int
    status: str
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
    status: str
    current_stage_key: str | None
    total_score: float | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    error_message: str | None


class PipelineStageStatusRead(BaseModel):
    stage_key: str
    name: str
    group: str
    status: str = Field(description="waiting, running, completed or failed")
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    message: str | None
