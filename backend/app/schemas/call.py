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
    avg_duration_seconds: float | None = Field(
        default=None, description="Average duration of this call type (in seconds)"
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
    storage_uri: str = Field(min_length=1, max_length=500, examples=["supabase://calls-audio/call-1.aac"])
    audio_format: str = Field(min_length=1, max_length=16, examples=["wav"])
    duration_seconds: int = Field(gt=0)
    started_at: AwareDatetime


class AudioUrlResponse(BaseModel):
    url: str
    expires_at: datetime
    audio_format: str
    duration_seconds: int