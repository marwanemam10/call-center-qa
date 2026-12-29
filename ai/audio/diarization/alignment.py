"""Pure, deterministic word-level alignment with speaker diarization turns."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ai.audio.schemas import (
    AlignedSegment,
    AlignedTranscript,
    ASROutput,
    DiarizationTurn,
    WordTimestamp,
)

UNKNOWN_SPEAKER = "unknown"


def _coerce_asr_output(asr_output: ASROutput | Mapping[str, Any]) -> ASROutput:
    """Accept an ``ASROutput`` model (from any compatible module) or a plain mapping."""
    if isinstance(asr_output, ASROutput):
        return asr_output
    if hasattr(asr_output, "model_dump"):
        return ASROutput.model_validate(asr_output.model_dump())
    return ASROutput.model_validate(asr_output)


def _coerce_turns(
    diarization_turns: Sequence[DiarizationTurn | Mapping[str, Any]],
) -> list[DiarizationTurn]:
    """Normalize and sort diarization turns ascending by (start, end, speaker)."""
    normalized: list[DiarizationTurn] = []
    for turn in diarization_turns:
        if isinstance(turn, DiarizationTurn):
            normalized.append(turn)
        elif hasattr(turn, "model_dump"):
            normalized.append(DiarizationTurn.model_validate(turn.model_dump()))
        else:
            normalized.append(DiarizationTurn.model_validate(turn))
    normalized.sort(key=lambda t: (t.start, t.end, t.speaker))
    return normalized


def _assign_speaker(word: WordTimestamp, turns: Sequence[DiarizationTurn]) -> str:
    """Assign a speaker label to a single word using max overlap, then nearest midpoint."""
    if not turns:
        return UNKNOWN_SPEAKER

    best_speaker: str | None = None
    best_overlap = 0.0

    for turn in turns:
        overlap = min(word.end, turn.end) - max(word.start, turn.start)
        if overlap > best_overlap:
            best_overlap = overlap
            best_speaker = turn.speaker

    if best_speaker is not None:
        return best_speaker

    word_mid = (word.start + word.end) / 2.0
    nearest_turn = min(
        turns,
        key=lambda t: (abs(word_mid - ((t.start + t.end) / 2.0)), t.start, t.speaker),
    )
    return nearest_turn.speaker


def align_words_with_diarization(
    asr_output: ASROutput | Mapping[str, Any],
    diarization_turns: Sequence[DiarizationTurn | Mapping[str, Any]],
) -> AlignedTranscript:
    """Align ASR word timestamps with speaker diarization turns.

    Logic:
        1. Sort ``words`` and ``diarization_turns`` ascending by ``start`` for determinism.
        2. Assign each word to the speaker turn with the maximum time overlap.
        3. For words falling in a gap (no overlap), assign the nearest turn by midpoint distance.
        4. If ``diarization_turns`` is empty, assign all words to ``"unknown"``.
        5. Group consecutive words with the same speaker into a single segment, starting a new
           segment whenever the speaker changes (regardless of gap size).
        6. Preserve ``audio_id``, ``agent_id``, ``duration``, and ``language`` untouched.

    Args:
        asr_output: ASR result containing word-level timestamps.
        diarization_turns: Speaker turns (dicts or ``DiarizationTurn`` models).

    Returns:
        Deterministic ``AlignedTranscript`` with zero dropped words.
    """
    asr = _coerce_asr_output(asr_output)
    turns = _coerce_turns(diarization_turns)
    words = sorted(asr.words, key=lambda w: (w.start, w.end))

    segments: list[AlignedSegment] = []
    cur_speaker: str | None = None
    cur_start = 0.0
    cur_end = 0.0
    cur_words: list[str] = []

    for word in words:
        speaker = _assign_speaker(word, turns)
        if cur_speaker is not None and speaker != cur_speaker:
            segments.append(
                AlignedSegment(
                    start=round(cur_start, 2),
                    end=round(cur_end, 2),
                    speaker=cur_speaker,
                    text=" ".join(cur_words),
                )
            )
            cur_words = []
            cur_speaker = None

        if cur_speaker is None:
            cur_speaker = speaker
            cur_start = word.start
            cur_end = word.end
        else:
            cur_end = max(cur_end, word.end)
        cur_words.append(word.word)

    if cur_speaker is not None and cur_words:
        segments.append(
            AlignedSegment(
                start=round(cur_start, 2),
                end=round(cur_end, 2),
                speaker=cur_speaker,
                text=" ".join(cur_words),
            )
        )

    return AlignedTranscript(
        audio_id=asr.audio_id,
        agent_id=asr.agent_id,
        duration=asr.duration,
        language=asr.language,
        segments=segments,
    )
