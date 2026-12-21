"""Tests for overlap detection, segment merging, and diarization summary metrics."""

from __future__ import annotations

import pytest

from nemotron3_diarization.overlap import (
    OverlapRegion,
    find_overlaps,
    merge_adjacent,
    speaker_stats,
    summarize,
)
from nemotron3_diarization.schema import DiarizationResult, SpeakerSegment


def test_find_overlaps_empty_and_single() -> None:
    assert find_overlaps([]) == []
    assert find_overlaps([SpeakerSegment(0.0, 2.0, "speaker_0")]) == []


def test_find_overlaps_touching_segments_produce_no_overlap() -> None:
    segs = [
        SpeakerSegment(0.0, 2.0, "speaker_0"),
        SpeakerSegment(2.0, 5.0, "speaker_1"),
    ]
    assert find_overlaps(segs) == []


def test_find_overlaps_partial_and_three_speakers() -> None:
    segs = [
        SpeakerSegment(0.0, 5.0, "speaker_0"),
        SpeakerSegment(2.0, 6.0, "speaker_1"),
        SpeakerSegment(3.0, 4.0, "speaker_2"),
        SpeakerSegment(8.0, 10.0, "speaker_0"),
        SpeakerSegment(9.0, 11.0, "speaker_1"),
    ]
    overlaps = find_overlaps(segs)
    assert overlaps == [
        OverlapRegion(2.0, 3.0, ("speaker_0", "speaker_1")),
        OverlapRegion(3.0, 4.0, ("speaker_0", "speaker_1", "speaker_2")),
        OverlapRegion(4.0, 5.0, ("speaker_0", "speaker_1")),
        OverlapRegion(9.0, 10.0, ("speaker_0", "speaker_1")),
    ]
    assert overlaps[1].duration == pytest.approx(1.0)


def test_find_overlaps_same_speaker_nested_not_counted() -> None:
    segs = [
        SpeakerSegment(0.0, 5.0, "speaker_0"),
        SpeakerSegment(1.0, 3.0, "speaker_0"),
    ]
    assert find_overlaps(segs) == []


def test_zero_duration_protection() -> None:
    empty_result = DiarizationResult("empty.wav", 0.0, (), "demo")
    metrics = summarize(empty_result)
    assert metrics.speech_time_s == 0.0
    assert metrics.speech_ratio == 0.0
    assert metrics.overlap_time_s == 0.0
    assert metrics.overlap_ratio == 0.0
    assert metrics.num_overlap_regions == 0
    assert metrics.silence_time_s == 0.0
    assert speaker_stats(empty_result) == {}


def test_merge_adjacent_gap_confidence_and_min_duration() -> None:
    original = [
        SpeakerSegment(0.0, 1.0, "speaker_0", 0.8),
        SpeakerSegment(1.2, 3.2, "speaker_0", 0.5),  # gap 0.2 <= 0.3 -> merges (dur 1.0 + 2.0)
        SpeakerSegment(4.0, 4.2, "speaker_0", 0.9),  # gap 0.8 > 0.3 -> dropped (<0.5)
        SpeakerSegment(1.5, 2.5, "speaker_1", None),
        SpeakerSegment(2.7, 3.7, "speaker_1", 0.9),  # gap 0.2 <= 0.3 -> merges, conf becomes None
    ]
    snapshot = list(original)
    merged = merge_adjacent(original, max_gap_s=0.3, min_duration_s=0.5)

    assert original == snapshot  # input not mutated
    assert len(merged) == 2

    # First merged segment: speaker_0 [0.0, 3.2], weighted conf = (1.0*0.8 + 2.0*0.5) / 3.0 = 0.6
    assert merged[0].speaker == "speaker_0"
    assert merged[0].start == pytest.approx(0.0)
    assert merged[0].end == pytest.approx(3.2)
    assert merged[0].confidence == pytest.approx(0.6)

    # Second merged segment: speaker_1 [1.5, 3.7], confidence=None
    assert merged[1].speaker == "speaker_1"
    assert merged[1].start == pytest.approx(1.5)
    assert merged[1].end == pytest.approx(3.7)
    assert merged[1].confidence is None


def test_summarize_and_speaker_stats_hand_computed() -> None:
    # 10.0s audio:
    #   speaker_0: [0.0, 4.0] (4.0s) and [8.0, 9.0] (1.0s) -> talk_time = 5.0s, 2 turns
    #   speaker_1: [3.0, 7.0] (4.0s)                       -> talk_time = 4.0s, 1 turn
    # Union of speech: [0.0, 7.0] (7.0s) U [8.0, 9.0] (1.0s) = 8.0s
    # Overlap region:  [3.0, 4.0] (1.0s) -> 1 region, overlap_time = 1.0s
    # Ratios:
    #   speech_ratio  = 8.0 / 10.0 = 0.8
    #   overlap_ratio = 1.0 / 8.0  = 0.125
    #   silence_time  = 10.0 - 8.0 = 2.0
    #   speaker_0 share = 5.0 / 8.0 = 0.625
    #   speaker_1 share = 4.0 / 8.0 = 0.5
    result = DiarizationResult(
        source_name="call.wav",
        duration_s=10.0,
        segments=(
            SpeakerSegment(0.0, 4.0, "speaker_0"),
            SpeakerSegment(3.0, 7.0, "speaker_1"),
            SpeakerSegment(8.0, 9.0, "speaker_0"),
        ),
        model_name="demo",
    )

    metrics = summarize(result)
    assert metrics.speech_time_s == pytest.approx(8.0)
    assert metrics.speech_ratio == pytest.approx(0.8)
    assert metrics.overlap_time_s == pytest.approx(1.0)
    assert metrics.overlap_ratio == pytest.approx(0.125)
    assert metrics.num_overlap_regions == 1
    assert metrics.silence_time_s == pytest.approx(2.0)

    stats = speaker_stats(result)
    assert list(stats.keys()) == ["speaker_0", "speaker_1"]
    assert stats["speaker_0"].talk_time_s == pytest.approx(5.0)
    assert stats["speaker_0"].num_turns == 2
    assert stats["speaker_0"].share_of_speech == pytest.approx(0.625)
    assert stats["speaker_1"].talk_time_s == pytest.approx(4.0)
    assert stats["speaker_1"].num_turns == 1
    assert stats["speaker_1"].share_of_speech == pytest.approx(0.5)
