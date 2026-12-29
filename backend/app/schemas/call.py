from datetime import date, datetime

from pydantic import AwareDatetime, BaseModel, Field


class AgentSummary(BaseModel):
    id: int
    full_name: str


class CallRead(BaseModel):
    id: int
    agent: AgentSummary
    ticket_id: int
    shift_id: int
    category: str
    subcategory: str
    is_complaint: bool
    audio_format: str
    duration_seconds: int
    duration_seconds: int | None = Field(
        description="Average duration of this call type"
    )
    duration_ratio: float | None = Field(
        description="duration / average duration of the call type (above 1.0 = out of average)"
    )
    started_at: datetime
    business_date: date
    created_at: datetime


class CallCreate(BaseModel):
    """Register a call that already exists in storage."""

    agent_id: int
    ticket_id: int
    storage_uri: str = Field(min_length=1, max_length=1024, examples=["local://calls/2026-12-17/call_001.wav"])
    audio_format: str = Field(min_length=1, max_length=16, examples=["wav"])
    duration_seconds: int = Field(gt=0)
    started_at: AwareDatetime


class AudioUrlResponse(BaseModel):
    url: str
    expires_in_seconds: int