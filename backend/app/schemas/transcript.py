from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class TranscriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    call_id: int
    language: str | None
    full_text: str
    segments: Any | None  # JSON column: speaker/time-stamped segments
    asr_model: str | None
    created_at: datetime