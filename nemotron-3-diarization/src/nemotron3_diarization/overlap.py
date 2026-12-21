"""Pure-Python overlap detection, segment merging, and diarization summary metrics.

Metric definitions:
    - ``speech_time_s``: Total duration of the union of all speaker segments (seconds).
    - ``speech_ratio``: ``speech_time_s / duration_s`` (``0.0`` when ``duration_s == 0``).
    - ``overlap_time_s``: Total duration where two or more distinct speakers are active
      simultaneously (seconds).
    - ``overlap_ratio``: ``overlap_time_s / speech_time_s`` (``0.0`` when ``speech_time_s == 0``).
    - ``num_overlap_regions``: Count of maximal contiguous multi-speaker overlap regions.
    - ``silence_time_s``: ``max(0.0, duration_s - speech_time_s)`` (seconds).
    - ``SpeakerStats.talk_time_s``: Union duration of a single speaker's segments (seconds).
    - ``SpeakerStats.share_of_speech``: ``talk_time_s / speech_time_s``. Because speakers may
      overlap, the sum of shares across speakers can exceed ``1.0``.

Note:
    This module does NOT compute Diarization Error Rate (DER). DER requires reference
    ground-truth annotations; use an established offline scorer such as ``pyannote.metrics``
    or ``dscore`` for DER evaluation.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from nemotron3_diarization.schema import DiarizationResult, SpeakerSegment

EPS = 1e-6


@dataclass(frozen=True, slots=True)
class OverlapRegion:
    """A maximal contiguous time interval where two or more distinct speakers overlap.

    Attributes:
        start: Region start time in seconds.
        end: Region end time in seconds.
        speakers: Sorted tuple of two or more distinct active speaker labels.
    """

    start: float
    end: float
    speakers: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError(f"OverlapRegion end ({self.end}) must be > start ({self.start})")
        if len(self.speakers) < 2:
            raise ValueError("OverlapRegion must contain at least two distinct speakers")

    @property
    def duration(self) -> float:
        """Return the duration of the overlap region in seconds."""
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class SpeakerStats:
    """Per-speaker speaking statistics for a diarization result.

    Attributes:
        talk_time_s: Union duration of all segments for this speaker (seconds).
        num_turns: Number of segments attributed to this speaker.
        share_of_speech: ``talk_time_s`` divided by the union of all speech time
            (``0.0`` when there is no speech). May sum to more than ``1.0`` across
            speakers when overlap is present.
    """

    talk_time_s: float
    num_turns: int
    share_of_speech: float


@dataclass(frozen=True, slots=True)
class DiarizationMetrics:
    """Summary speech and overlap metrics for a ``DiarizationResult``."""

    speech_time_s: float
    speech_ratio: float
    overlap_time_s: float
    overlap_ratio: float
    num_overlap_regions: int
    silence_time_s: float


def _union_duration(segments: Sequence[SpeakerSegment]) -> float:
    """Compute the total duration of the union of segments in O(n log n) time."""
    if not segments:
        return 0.0
    intervals = sorted((seg.start, seg.end) for seg in segments)
    total = 0.0
    cur_start, cur_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= cur_end + EPS:
            if end > cur_end:
                cur_end = end
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    total += cur_end - cur_start
    return total


def find_overlaps(segments: Sequence[SpeakerSegment]) -> list[OverlapRegion]:
    """Find maximal time regions where two or more distinct speakers are active.

    Uses an O(n log n) sweep-line over segment boundaries. Touching segments
    (``a.end == b.start`` within ``EPS``) and same-speaker self-overlaps are not
    reported as overlaps. Adjacent regions with identical speaker sets are merged.

    Args:
        segments: Sequence of ``SpeakerSegment`` instances.

    Returns:
        Sorted list of disjoint ``OverlapRegion`` instances.
    """
    if len(segments) < 2:
        return []

    # Process end events (-1) before start events (+1) at equal timestamps so
    # touching segments do not create spurious zero-width overlaps.
    events: list[tuple[float, int, str]] = []
    for seg in segments:
        events.append((seg.start, 1, seg.speaker))
        events.append((seg.end, -1, seg.speaker))
    events.sort(key=lambda item: (item[0], item[1], item[2]))

    active_counts: dict[str, int] = {}
    regions: list[OverlapRegion] = []

    idx = 0
    num_events = len(events)
    while idx < num_events:
        cur_time = events[idx][0]
        while idx < num_events and abs(events[idx][0] - cur_time) <= EPS:
            _, delta, speaker = events[idx]
            new_count = active_counts.get(speaker, 0) + delta
            if new_count <= 0:
                active_counts.pop(speaker, None)
            else:
                active_counts[speaker] = new_count
            idx += 1

        if idx >= num_events:
            break

        next_time = events[idx][0]
        if next_time - cur_time <= EPS or len(active_counts) < 2:
            continue

        speakers = tuple(sorted(active_counts.keys()))
        if (
            regions
            and abs(regions[-1].end - cur_time) <= EPS
            and regions[-1].speakers == speakers
        ):
            prev = regions[-1]
            regions[-1] = OverlapRegion(start=prev.start, end=next_time, speakers=speakers)
        else:
            regions.append(OverlapRegion(start=cur_time, end=next_time, speakers=speakers))

    return regions


def merge_adjacent(
    segments: Sequence[SpeakerSegment],
    *,
    max_gap_s: float = 0.0,
    min_duration_s: float = 0.0,
) -> list[SpeakerSegment]:
    """Merge consecutive same-speaker segments and filter short segments.

    Consecutive segments of the same speaker are merged when the gap between them
    is at most ``max_gap_s``. Confidence of a merged segment is the duration-weighted
    mean when all contributing segments have confidence, or ``None`` otherwise.
    After merging, segments shorter than ``min_duration_s`` are dropped.

    Args:
        segments: Input sequence of ``SpeakerSegment`` instances (not mutated).
        max_gap_s: Maximum allowed silence gap (seconds) for merging same-speaker turns.
        min_duration_s: Minimum segment duration (seconds) to retain after merging.

    Returns:
        New deterministically sorted list of merged ``SpeakerSegment`` instances.

    Raises:
        ValueError: If ``max_gap_s`` or ``min_duration_s`` is negative or non-finite.
    """
    if not math.isfinite(max_gap_s) or max_gap_s < 0.0:
        raise ValueError(f"max_gap_s must be finite and >= 0, got {max_gap_s}")
    if not math.isfinite(min_duration_s) or min_duration_s < 0.0:
        raise ValueError(f"min_duration_s must be finite and >= 0, got {min_duration_s}")

    if not segments:
        return []

    by_speaker: dict[str, list[SpeakerSegment]] = defaultdict(list)
    for seg in segments:
        by_speaker[seg.speaker].append(seg)

    merged: list[SpeakerSegment] = []
    for speaker, spk_segments in by_speaker.items():
        spk_segments.sort(key=lambda s: (s.start, s.end))
        first = spk_segments[0]
        cur_start = first.start
        cur_end = first.end
        weight_sum = first.duration
        conf_weighted_sum = (
            (first.confidence * first.duration) if first.confidence is not None else 0.0
        )
        has_all_conf = first.confidence is not None

        for seg in spk_segments[1:]:
            if seg.start - cur_end <= max_gap_s + EPS:
                if seg.end > cur_end:
                    cur_end = seg.end
                seg_dur = seg.duration
                weight_sum += seg_dur
                if seg.confidence is None:
                    has_all_conf = False
                elif has_all_conf:
                    conf_weighted_sum += seg.confidence * seg_dur
            else:
                merged_conf = (
                    min(1.0, max(0.0, conf_weighted_sum / weight_sum)) if has_all_conf else None
                )
                if cur_end - cur_start + EPS >= min_duration_s:
                    merged.append(
                        SpeakerSegment(
                            start=cur_start,
                            end=cur_end,
                            speaker=speaker,
                            confidence=merged_conf,
                        )
                    )
                cur_start = seg.start
                cur_end = seg.end
                weight_sum = seg.duration
                has_all_conf = seg.confidence is not None
                conf_weighted_sum = (
                    (seg.confidence * seg.duration) if seg.confidence is not None else 0.0
                )

        merged_conf = min(1.0, max(0.0, conf_weighted_sum / weight_sum)) if has_all_conf else None
        if cur_end - cur_start + EPS >= min_duration_s:
            merged.append(
                SpeakerSegment(
                    start=cur_start,
                    end=cur_end,
                    speaker=speaker,
                    confidence=merged_conf,
                )
            )

    merged.sort(key=lambda s: (s.start, s.end, s.speaker))
    return merged


def speaker_stats(result: DiarizationResult) -> dict[str, SpeakerStats]:
    """Compute per-speaker talk time, turn count, and share of total speech union.

    Args:
        result: Validated ``DiarizationResult``.

    Returns:
        Mapping from speaker label to ``SpeakerStats``, ordered by first appearance.
    """
    if not result.segments:
        return {}

    total_speech_s = _union_duration(result.segments)
    by_speaker: dict[str, list[SpeakerSegment]] = defaultdict(list)
    for seg in result.segments:
        by_speaker[seg.speaker].append(seg)

    stats: dict[str, SpeakerStats] = {}
    for speaker, spk_segments in by_speaker.items():
        talk_time_s = _union_duration(spk_segments)
        share = (talk_time_s / total_speech_s) if total_speech_s > 0.0 else 0.0
        stats[speaker] = SpeakerStats(
            talk_time_s=talk_time_s,
            num_turns=len(spk_segments),
            share_of_speech=share,
        )
    return stats


def summarize(result: DiarizationResult) -> DiarizationMetrics:
    """Compute summary speech, overlap, and silence metrics for a ``DiarizationResult``.

    Args:
        result: Validated ``DiarizationResult``.

    Returns:
        A ``DiarizationMetrics`` summary.
    """
    speech_time_s = _union_duration(result.segments)
    overlaps = find_overlaps(result.segments)
    overlap_time_s = sum(region.duration for region in overlaps)
    speech_ratio = (speech_time_s / result.duration_s) if result.duration_s > 0.0 else 0.0
    overlap_ratio = (overlap_time_s / speech_time_s) if speech_time_s > 0.0 else 0.0
    silence_time_s = max(0.0, result.duration_s - speech_time_s)

    return DiarizationMetrics(
        speech_time_s=speech_time_s,
        speech_ratio=speech_ratio,
        overlap_time_s=overlap_time_s,
        overlap_ratio=overlap_ratio,
        num_overlap_regions=len(overlaps),
        silence_time_s=silence_time_s,
    )
