"""Pydantic contracts for diarization and word-level alignment."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    """Single word with start and end timestamps in seconds."""

    word: str
    start: float
    end: float


class ASROutput(BaseModel):
    """Input contract from the ASR step (Step 1 -> Diarization/Alignment)."""

    audio_id: str | int
    agent_id: str | int
    duration: float | None = None
    language: str | None = None
    raw_text: str = ""
    words: list[WordTimestamp] = Field(default_factory=list)


class DiarizationTurn(BaseModel):
    """Single speaker turn produced by the diarization model/API."""

    start: float
    end: float
    speaker: str


class AlignedSegment(BaseModel):
    """Contiguous same-speaker transcript segment with timestamps."""

    start: float
    end: float
    speaker: str
    text: str


class AlignedTranscript(BaseModel):
    """Output contract produced by diarization + word-level alignment."""

    audio_id: str | int
    agent_id: str | int
    duration: float | None = None
    language: str | None = None
    segments: list[AlignedSegment] = Field(default_factory=list)

    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Serialize to UTF-8 JSON."""
        return json.dumps(self.model_dump(), ensure_ascii=ensure_ascii, indent=indent)
