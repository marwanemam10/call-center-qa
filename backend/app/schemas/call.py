from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

AnalysisStatusLiteral = Literal[
    "not_sampled", "pending", "processing", "completed", "failed"
]


class AgentSummary(BaseModel):
    id: int
    full_name: str


class CallTicketSummary(BaseModel):
    id: int
    ticket_code: str = Field(examples=["TKT-9064"])
    category: str
    subcategory: str
    is_complaint: bool


class CallShiftSummary(BaseModel):
    id: int
    name: str


class CallRead(BaseModel):
    id: int
    call_code: str = Field(examples=["CALL-9064"])
    agent: AgentSummary
    ticket: CallTicketSummary
    shift: CallShiftSummary
    started_at: datetime
    business_date: date
    duration_seconds: int
    analysis_status: AnalysisStatusLiteral = Field(
        description="not_sampled, pending, processing, completed or failed"
    )
    slot_type: str | None = Field(
        default=None, description="Selection slot type, null when not sampled"
    )
    total_score: float | None = Field(
        default=None, description="Latest analysis run total score, null until scored"
    )
    audio_format: str
    avg_duration_seconds: float | None = Field(
        default=None, description="Average duration of this call type (in seconds)"
    )
    duration_ratio: float | None = Field(
        default=None,
        description="duration / average duration of the call type (above 1.0 = out of average)",
    )
    created_at: datetime


class CallCreate(BaseModel):
    """Register a call that already exists in storage."""

    agent_id: int
    ticket_id: int
    storage_uri: str = Field(min_length=1, max_length=500, examples=["supabase://calls-audio/call-1.aac"])
    audio_format: str = Field(min_length=1, max_length=16, examples=["wav"])
    duration_seconds: int = Field(gt=0)
    started_at: AwareDatetime


class AudioUrlResponse(BaseModel):
    url: str
    expires_at: datetime
    audio_format: str
    duration_seconds: int