"""Deterministic clean-up applied after the LLM (no rule-based classification)."""
from ..schemas import LLMLabel

ALLOWED = {
    "negative": {"frustration", "anger", "anxiety", "disappointment", "confusion"},
    "positive": {"gratitude", "satisfaction", "relief"},
}


def apply_rules(label: LLMLabel) -> LLMLabel:
    polarity = "unclear" if label.confidence == "low" else label.polarity
    confidence = "low" if polarity == "unclear" else label.confidence
    scored = polarity in ALLOWED
    return label.model_copy(update={
        "polarity": polarity,
        "confidence": confidence,
        "intensity": (label.intensity or "mild") if scored else None,
        "emotions": [e for e in label.emotions if e in ALLOWED.get(polarity, set())],
    })
