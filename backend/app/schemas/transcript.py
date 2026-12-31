from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SpeakerRoleLiteral = Literal["agent", "customer", "unknown"]


class SegmentRead(BaseModel):
    """One diarized/judged transcript segment (matches ai/audio/schemas.JudgedSegment)."""

    model_config = ConfigDict(from_attributes=True)

    start: float
    end: float
    speaker: SpeakerRoleLiteral = Field(description="agent, customer or unknown")
    text: str


class TranscriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    call_id: int
    language: str | None
    full_text: str
    segments: list[SegmentRead]
    asr_model: str | None
    created_at: datetime
