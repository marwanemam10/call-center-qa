from pathlib import Path

from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    """Single word with start and end timestamps in seconds."""

    word: str
    start: float
    end: float


class TranscriptSegment(BaseModel):
    """Sentence- or pause-level transcript segment with timestamps in seconds."""

    start: float
    end: float
    text: str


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
    """Transcription and word-level timing result returned by Cohere Transcribe 2."""

    text: str = ""
    language: str | None = None
    duration: float | None = None
    words: list[WordTimestamp] = Field(default_factory=list)
    model: str
    elapsed_seconds: float


class JudgeResult(BaseModel):
    """Verification output returned by the multimodal ASR Judge."""

    transcript_segments: list[TranscriptSegment] = Field(default_factory=list)
    corrections: list[CorrectionItem] = Field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    model: str
    elapsed_seconds: float
    raw_response: str = ""


class ASRResult(BaseModel):
    """Unified output of the Cohere + Gemini Judge ASR pipeline."""

    audio_path: str
    duration: float | None = None
    language: str | None = None
    raw_text: str
    words: list[WordTimestamp] = Field(default_factory=list)
    initial_segments: list[TranscriptSegment] = Field(default_factory=list)
    final_segments: list[TranscriptSegment] = Field(default_factory=list)
    corrections: list[CorrectionItem] = Field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    judge_applied: bool = False
    timings: dict[str, float] = Field(default_factory=dict)

    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Serialize the ASR result to UTF-8 JSON with alias keys (`from`/`to`)."""
        import json

        return json.dumps(self.model_dump(by_alias=True), ensure_ascii=ensure_ascii, indent=indent)
