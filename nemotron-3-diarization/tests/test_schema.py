"""Tests for the diarization output schema."""

from __future__ import annotations

import json
import math
from typing import Any

import pytest

from nemotron3_diarization.schema import (
    SCHEMA_VERSION,
    DiarizationResult,
    SchemaError,
    SchemaVersionError,
    SpeakerSegment,
)


def test_speaker_segment_valid_and_duration() -> None:
    seg = SpeakerSegment(start=1.25, end=3.75, speaker="speaker_0", confidence=0.92)
    assert seg.start == 1.25
    assert seg.end == 3.75
    assert seg.duration == pytest.approx(2.5)
    assert seg.to_dict() == {
        "start": 1.25,
        "end": 3.75,
        "speaker": "speaker_0",
        "confidence": 0.92,
    }


@pytest.mark.parametrize(
    ("start", "end", "speaker", "confidence"),
    [
        (-0.1, 1.0, "speaker_0", None),
        (2.0, 2.0, "speaker_0", None),
        (3.0, 2.0, "speaker_0", None),
        (0.0, 1.0, "", None),
        (0.0, 1.0, "   ", None),
        (math.nan, 1.0, "speaker_0", None),
        (0.0, math.inf, "speaker_0", None),
        (0.0, 1.0, "speaker_0", 1.5),
        (0.0, 1.0, "speaker_0", -0.01),
        (0.0, 1.0, "speaker_0", math.nan),
    ],
)
def test_speaker_segment_invalid_inputs(
    start: float,
    end: float,
    speaker: str,
    confidence: float | None,
) -> None:
    with pytest.raises(SchemaError):
        SpeakerSegment(start=start, end=end, speaker=speaker, confidence=confidence)


def test_speaker_segment_null_confidence_and_missing_in_from_dict() -> None:
    seg = SpeakerSegment(start=0.1234, end=1.5678, speaker="speaker_0")
    as_dict = seg.to_dict()
    assert "confidence" in as_dict
    assert as_dict["confidence"] is None
    assert as_dict["start"] == 0.123
    assert as_dict["end"] == 1.568

    rebuilt = SpeakerSegment.from_dict({"start": 0.123, "end": 1.568, "speaker": "speaker_0"})
    assert rebuilt.confidence is None


def test_diarization_result_round_trip() -> None:
    result = DiarizationResult(
        source_name="call_01.wav",
        duration_s=10.0,
        segments=(
            SpeakerSegment(0.0, 2.5, "speaker_0"),
            SpeakerSegment(2.0, 6.0, "speaker_1", 0.9),
        ),
        model_name="nvidia/Nemotron-3-Diarization",
    )
    payload = result.to_json()
    parsed = json.loads(payload)
    assert parsed["schema_version"] == SCHEMA_VERSION
    assert parsed["num_speakers"] == 2
    assert parsed["speakers"] == ["speaker_0", "speaker_1"]
    assert parsed["segments"][0]["confidence"] is None

    rebuilt = DiarizationResult.from_json(payload)
    assert rebuilt == result


def test_diarization_result_sorting_and_first_appearance_speakers() -> None:
    result = DiarizationResult(
        source_name="sample.wav",
        duration_s=12.0,
        segments=(
            SpeakerSegment(5.0, 7.0, "speaker_2"),
            SpeakerSegment(1.0, 3.0, "speaker_1"),
            SpeakerSegment(1.0, 2.0, "speaker_0"),
            SpeakerSegment(8.0, 9.0, "speaker_0"),
        ),
        model_name="demo",
    )
    assert [(s.start, s.end, s.speaker) for s in result.segments] == [
        (1.0, 2.0, "speaker_0"),
        (1.0, 3.0, "speaker_1"),
        (5.0, 7.0, "speaker_2"),
        (8.0, 9.0, "speaker_0"),
    ]
    assert result.speakers == ("speaker_0", "speaker_1", "speaker_2")
    assert result.num_speakers == 3


def test_diarization_result_arabic_metadata_round_trip() -> None:
    result = DiarizationResult(
        source_name="arabic_call.wav",
        duration_s=5.0,
        segments=(SpeakerSegment(0.0, 4.0, "speaker_0"),),
        model_name="demo",
        metadata={"language": "العربية", "notes": "مكالمة خدمة العملاء"},
    )
    raw_json = result.to_json()
    assert "العربية" in raw_json
    assert "مكالمة خدمة العملاء" in raw_json
    assert DiarizationResult.from_json(raw_json) == result


def test_diarization_result_rejects_full_path_and_exceeding_duration() -> None:
    with pytest.raises(SchemaError):
        DiarizationResult(
            source_name="audio/call.wav",
            duration_s=5.0,
            segments=(),
            model_name="demo",
        )

    with pytest.raises(ValueError):
        DiarizationResult(
            source_name="call.wav",
            duration_s=5.0,
            segments=(SpeakerSegment(4.0, 5.1, "speaker_0"),),
            model_name="demo",
        )


def test_diarization_result_schema_version_mismatch() -> None:
    bad_payload: dict[str, Any] = {
        "schema_version": "99.0",
        "source_name": "a.wav",
        "duration_s": 5.0,
        "model_name": "demo",
        "segments": [],
    }
    with pytest.raises(SchemaVersionError):
        DiarizationResult.from_dict(bad_payload)
