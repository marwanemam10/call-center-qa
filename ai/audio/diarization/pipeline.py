"""Orchestrator combining DeepInfra diarization and word-level alignment."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .alignment import align_words_with_diarization
from .diarizer import run_diarization
from .schemas import AlignedTranscript, ASROutput


def run_diarization_and_alignment(
    audio_path: str,
    asr_output: ASROutput | Mapping[str, Any],
) -> AlignedTranscript:
    """Run speaker diarization on ``audio_path`` and align it with ``asr_output``."""
    diarization_turns = run_diarization(audio_path)
    return align_words_with_diarization(asr_output, diarization_turns)
