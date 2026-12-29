"""Unit tests for deterministic word-level diarization alignment."""

from __future__ import annotations

from typing import Any

from ai.audio.diarization import (
    ASROutput,
    WordTimestamp,
    align_words_with_diarization,
    run_diarization_and_alignment,
)


def _make_asr(words: list[tuple[str, float, float]]) -> ASROutput:
    return ASROutput(
        audio_id="12",
        agent_id="7",
        duration=187.39,
        language="ar",
        raw_text=" ".join(w for w, _, _ in words),
        words=[WordTimestamp(word=w, start=s, end=e) for w, s, e in words],
    )


def _count_output_words(segments: list[Any]) -> int:
    return sum(len(seg.text.split()) for seg in segments)


def test_standard_two_speaker_conversation() -> None:
    asr = _make_asr(
        [
            ("مساء", 0.96, 1.28),
            ("الخير", 1.30, 1.80),
            ("بنك", 1.85, 2.20),
            ("رقيب", 2.25, 2.75),
            ("أهلا", 4.48, 4.90),
            ("يا", 4.92, 5.05),
            ("أستاذة", 5.08, 5.60),
        ]
    )
    turns = [
        {"start": 0.90, "end": 4.20, "speaker": "speaker_0"},
        {"start": 4.45, "end": 6.45, "speaker": "speaker_1"},
    ]

    result = align_words_with_diarization(asr, turns)

    assert result.audio_id == "12"
    assert result.agent_id == "7"
    assert result.duration == 187.39
    assert result.language == "ar"
    assert len(result.segments) == 2
    assert result.segments[0].speaker == "speaker_0"
    assert result.segments[0].text == "مساء الخير بنك رقيب"
    assert result.segments[0].start == 0.96
    assert result.segments[0].end == 2.75
    assert result.segments[1].speaker == "speaker_1"
    assert result.segments[1].text == "أهلا يا أستاذة"
    assert result.segments[1].start == 4.48
    assert result.segments[1].end == 5.60
    assert _count_output_words(result.segments) == len(asr.words)


def test_word_in_gap_assigned_to_nearest_turn_by_midpoint() -> None:
    asr = _make_asr(
        [
            ("مرحبا", 1.0, 1.5),
            ("نعم", 2.1, 2.3),  # midpoint 2.2 -> closer to turn 0 (mid 1.0) vs turn 1 (mid 4.5)
            ("شكرا", 3.6, 3.8),  # midpoint 3.7 -> closer to turn 1 (mid 4.5) vs turn 0 (mid 1.0)
            ("مع", 4.2, 4.6),
        ]
    )
    turns = [
        {"start": 0.0, "end": 2.0, "speaker": "speaker_0"},  # mid = 1.0
        {"start": 4.0, "end": 5.0, "speaker": "speaker_1"},  # mid = 4.5
    ]

    result = align_words_with_diarization(asr, turns)

    assert len(result.segments) == 2
    assert result.segments[0].speaker == "speaker_0"
    assert result.segments[0].text == "مرحبا نعم"
    assert result.segments[1].speaker == "speaker_1"
    assert result.segments[1].text == "شكرا مع"
    assert _count_output_words(result.segments) == len(asr.words)


def test_overlapping_speech_chooses_largest_overlap() -> None:
    asr = _make_asr(
        [
            ("كلمة", 2.0, 3.0),  # 0.2s overlap with speaker_0, 0.8s overlap with speaker_1
        ]
    )
    turns = [
        {"start": 0.0, "end": 2.2, "speaker": "speaker_0"},
        {"start": 2.2, "end": 5.0, "speaker": "speaker_1"},
    ]

    result = align_words_with_diarization(asr, turns)

    assert len(result.segments) == 1
    assert result.segments[0].speaker == "speaker_1"
    assert result.segments[0].text == "كلمة"
    assert _count_output_words(result.segments) == len(asr.words)


def test_rapid_speaker_switch_with_short_gap_starts_new_segment() -> None:
    asr = _make_asr(
        [
            ("ألو", 1.0, 1.5),
            ("أيوة", 1.6, 2.0),  # 0.1s gap, speaker switches
        ]
    )
    turns = [
        {"start": 0.9, "end": 1.55, "speaker": "speaker_0"},
        {"start": 1.55, "end": 2.1, "speaker": "speaker_1"},
    ]

    result = align_words_with_diarization(asr, turns)

    assert len(result.segments) == 2
    assert result.segments[0].speaker == "speaker_0"
    assert result.segments[0].text == "ألو"
    assert result.segments[1].speaker == "speaker_1"
    assert result.segments[1].text == "أيوة"
    assert _count_output_words(result.segments) == len(asr.words)


def test_empty_diarization_turns_assigns_unknown_without_dropping_words() -> None:
    asr = _make_asr(
        [
            ("واحد", 0.1, 0.4),
            ("اثنان", 0.5, 0.9),
            ("ثلاثة", 1.0, 1.4),
        ]
    )

    result = align_words_with_diarization(asr, [])

    assert len(result.segments) == 1
    assert result.segments[0].speaker == "unknown"
    assert result.segments[0].text == "واحد اثنان ثلاثة"
    assert result.segments[0].start == 0.1
    assert result.segments[0].end == 1.4
    assert _count_output_words(result.segments) == len(asr.words)


def test_unsorted_inputs_produce_deterministic_word_conserving_output() -> None:
    asr_dict = {
        "audio_id": "99",
        "agent_id": "3",
        "duration": 10.0,
        "language": "ar",
        "raw_text": "ب أ ج",
        "words": [
            {"word": "ج", "start": 5.0, "end": 5.5},
            {"word": "أ", "start": 0.5, "end": 1.0},
            {"word": "ب", "start": 1.2, "end": 1.6},
        ],
    }
    unsorted_turns = [
        {"start": 4.5, "end": 6.0, "speaker": "speaker_1"},
        {"start": 0.0, "end": 2.0, "speaker": "speaker_0"},
    ]

    result = align_words_with_diarization(asr_dict, unsorted_turns)

    assert result.audio_id == "99"
    assert result.agent_id == "3"
    assert result.duration == 10.0
    assert result.language == "ar"
    assert [s.text for s in result.segments] == ["أ ب", "ج"]
    assert [s.speaker for s in result.segments] == ["speaker_0", "speaker_1"]
    assert _count_output_words(result.segments) == len(asr_dict["words"])


def test_orchestrator_calls_diarizer_and_aligns(monkeypatch: Any) -> None:
    asr = _make_asr([("السلام", 0.5, 1.0), ("عليكم", 2.0, 2.5)])
    seen_paths: list[str] = []

    def _fake_diarize(audio_path: str) -> list[dict[str, Any]]:
        seen_paths.append(audio_path)
        return [
            {"start": 0.0, "end": 1.5, "speaker": "speaker_0"},
            {"start": 1.8, "end": 3.0, "speaker": "speaker_1"},
        ]

    monkeypatch.setattr("ai.audio.diarization.pipeline.run_diarization", _fake_diarize)

    result = run_diarization_and_alignment("dummy.wav", asr)
    assert seen_paths == ["dummy.wav"]
    assert [s.speaker for s in result.segments] == ["speaker_0", "speaker_1"]
    assert [s.text for s in result.segments] == ["السلام", "عليكم"]
