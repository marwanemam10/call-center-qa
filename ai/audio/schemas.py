"""Shared Pydantic contracts for the complete audio pipeline (ASR -> Diarization/Alignment -> Judge)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

SpeakerRole = Literal["agent", "customer", "unknown"]


class WordTimestamp(BaseModel):
    """Single word with start and end timestamps in seconds."""

    word: str
    start: float
    end: float


class CorrectionItem(BaseModel):
    """Single correction logged by the ASR Verification Judge."""

    source: str = Field(alias="from")
    target: str = Field(alias="to")
    reason: str = ""

    model_config = {"populate_by_name": True}


class PreparedAudio(BaseModel):
    """Audio payload prepared in memory for API upload."""

    filename: str
    content: bytes
    mime_type: str
    original_path: Path
    was_converted: bool = False


class CohereTranscriptionResult(BaseModel):
    """Internal transcription result returned by Cohere Transcribe 2."""

    text: str = ""
    language: str | None = None
    duration: float | None = None
    words: list[WordTimestamp] = Field(default_factory=list)
    model: str
    elapsed_seconds: float


class ASROutput(BaseModel):
    """Step 1 contract (ASR -> Diarization/Alignment)."""

    audio_id: str | int
    agent_id: str | int
    duration: float | None = None
    language: str | None = None
    raw_text: str = ""
    words: list[WordTimestamp] = Field(default_factory=list)

    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Serialize to UTF-8 JSON."""
        return json.dumps(self.model_dump(), ensure_ascii=ensure_ascii, indent=indent)


class DiarizationTurn(BaseModel):
    """Single speaker turn produced by the diarization model/API."""

    start: float
    end: float
    speaker: str


class AlignedSegment(BaseModel):
    """Contiguous same-speaker transcript segment with generic speaker labels."""

    start: float
    end: float
    speaker: str  # e.g. "speaker_1", "speaker_2", "SPEAKER_00"
    text: str


class AlignedTranscript(BaseModel):
    """Step 2 contract (Diarization/Alignment -> Judge)."""

    audio_id: str | int
    agent_id: str | int
    duration: float | None = None
    language: str | None = None
    segments: list[AlignedSegment] = Field(default_factory=list)

    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Serialize to UTF-8 JSON."""
        return json.dumps(self.model_dump(), ensure_ascii=ensure_ascii, indent=indent)


class JudgedSegment(BaseModel):
    """Final verified segment with mapped speaker role and exact timestamps."""

    start: float
    end: float
    speaker: SpeakerRole = "unknown"
    text: str


class JudgeResult(BaseModel):
    """Internal output returned by the multimodal Gemini Judge."""

    speaker_map: dict[str, SpeakerRole] = Field(default_factory=dict)
    segments: list[JudgedSegment] = Field(default_factory=list)
    corrections: list[CorrectionItem] = Field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    model: str
    elapsed_seconds: float
    raw_response: str = ""


class JudgedTranscript(BaseModel):
    """Step 3 final contract (Judge -> DB / LangGraph QA agents)."""

    audio_id: str | int
    agent_id: str | int
    duration: float | None = None
    language: str | None = None
    raw_text: str = ""
    speaker_map: dict[str, SpeakerRole] = Field(default_factory=dict)
    segments: list[JudgedSegment] = Field(default_factory=list)
    corrections: list[CorrectionItem] = Field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    judge_applied: bool = False
    timings: dict[str, float] = Field(default_factory=dict)

    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Serialize to UTF-8 JSON with alias keys (`from`/`to`)."""
        return json.dumps(self.model_dump(by_alias=True), ensure_ascii=ensure_ascii, indent=indent)
