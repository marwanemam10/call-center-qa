"""Shared contract between utterance_level and call_level."""
from typing import Literal

from pydantic import BaseModel

Polarity = Literal["positive", "neutral", "negative", "unclear"]
Intensity = Literal["mild", "strong"]
Confidence = Literal["low", "medium", "high"]
Emotion = Literal[
    "frustration", "anger", "anxiety", "disappointment", "confusion",
    "gratitude", "satisfaction", "relief",
]


class LLMLabel(BaseModel):
    segment_id: int
    polarity: Polarity
    intensity: Intensity | None = None
    emotions: list[Emotion] = []
    confidence: Confidence


class UtteranceSentiment(LLMLabel):
    start: float
    end: float
    speaker: Literal["customer"] = "customer"
    text: str


class UtteranceAnalysis(BaseModel):
    schema_version: str = "1.0"
    audio_id: str
    agent_id: str
    model: str
    utterances: list[UtteranceSentiment]
