"""Stable JSON-serializable output schema for speaker diarization results."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any

SCHEMA_VERSION = "1.0"
_DURATION_TOLERANCE_S = 0.05


class SchemaError(ValueError):
    """Base exception for diarization schema validation and serialization errors."""


class SchemaVersionError(SchemaError):
    """Raised when a serialized payload has an unsupported or missing schema_version."""


def _validate_finite_number(value: object, field_name: str) -> float:
    """Convert an int/float (excluding bool) to a finite float."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise SchemaError(f"{field_name} must be a number, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result):
        raise SchemaError(f"{field_name} must be finite, got {value!r}")
    return result


def _validate_non_empty_str(value: object, field_name: str) -> str:
    """Validate that a value is a non-empty, non-whitespace string."""
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{field_name} must be a non-empty string")
    return value


def _validate_source_name(source_name: object) -> str:
    """Ensure source_name is a non-empty basename with no directory components."""
    name = _validate_non_empty_str(source_name, "source_name")
    if (
        "/" in name
        or "\\" in name
        or PurePosixPath(name).name != name
        or PureWindowsPath(name).name != name
    ):
        raise SchemaError("source_name must be a basename without directory paths")
    return name


@dataclass(frozen=True, slots=True)
class SpeakerSegment:
    """A single contiguous speaker turn in seconds.

    Attributes:
        start: Segment start time in seconds (>= 0).
        end: Segment end time in seconds (> start).
        speaker: Non-empty speaker label (e.g. ``"speaker_0"``).
        confidence: Optional confidence score in ``[0.0, 1.0]``.
    """

    start: float
    end: float
    speaker: str
    confidence: float | None = None

    def __post_init__(self) -> None:
        start = _validate_finite_number(self.start, "start")
        end = _validate_finite_number(self.end, "end")
        if start < 0.0:
            raise SchemaError(f"start must be >= 0, got {start}")
        if end <= start:
            raise SchemaError(f"end ({end}) must be greater than start ({start})")

        speaker = _validate_non_empty_str(self.speaker, "speaker")

        confidence: float | None = None
        if self.confidence is not None:
            confidence = _validate_finite_number(self.confidence, "confidence")
            if not (0.0 <= confidence <= 1.0):
                raise SchemaError(f"confidence must be in [0, 1], got {confidence}")

        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)
        object.__setattr__(self, "speaker", speaker)
        object.__setattr__(self, "confidence", confidence)

    @property
    def duration(self) -> float:
        """Return the segment duration in seconds."""
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        """Serialize the segment to a JSON-friendly dictionary."""
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "speaker": self.speaker,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SpeakerSegment:
        """Deserialize a ``SpeakerSegment`` from a mapping."""
        if not isinstance(data, Mapping):
            raise SchemaError("Segment entry must be a mapping")
        for required_key in ("start", "end", "speaker"):
            if required_key not in data:
                raise SchemaError(f"Missing required segment field: {required_key}")
        return cls(
            start=data["start"],
            end=data["end"],
            speaker=data["speaker"],
            confidence=data.get("confidence"),
        )


@dataclass(frozen=True, slots=True)
class DiarizationResult:
    """Validated diarization output contract for downstream consumers.

    Attributes:
        source_name: Input audio filename (basename only, never a full path).
        duration_s: Total audio duration in seconds.
        segments: Tuple of ``SpeakerSegment`` objects, normalized in sorted order.
        model_name: Identifier of the diarization model that produced the result.
        metadata: Optional JSON-serializable metadata mapping.
    """

    source_name: str
    duration_s: float
    segments: tuple[SpeakerSegment, ...]
    model_name: str
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        source_name = _validate_source_name(self.source_name)
        duration_s = _validate_finite_number(self.duration_s, "duration_s")
        if duration_s < 0.0:
            raise SchemaError(f"duration_s must be >= 0, got {duration_s}")
        model_name = _validate_non_empty_str(self.model_name, "model_name")

        if not isinstance(self.segments, tuple):
            segments_iter = tuple(self.segments)
        else:
            segments_iter = self.segments

        for seg in segments_iter:
            if not isinstance(seg, SpeakerSegment):
                raise SchemaError(
                    f"segments must contain SpeakerSegment instances, got {type(seg).__name__}"
                )
            if seg.end > duration_s + _DURATION_TOLERANCE_S:
                raise SchemaError(
                    f"Segment end ({seg.end}) exceeds duration_s ({duration_s}) "
                    f"by more than {_DURATION_TOLERANCE_S}s"
                )

        sorted_segments = tuple(
            sorted(segments_iter, key=lambda s: (s.start, s.end, s.speaker))
        )

        if not isinstance(self.metadata, Mapping):
            raise SchemaError("metadata must be a mapping")
        metadata_copy: dict[str, Any] = dict(self.metadata)
        for key in metadata_copy:
            if not isinstance(key, str):
                raise SchemaError("metadata keys must be strings")
        try:
            json.dumps(metadata_copy, allow_nan=False, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise SchemaError(f"metadata must be JSON-serializable: {exc}") from exc

        object.__setattr__(self, "source_name", source_name)
        object.__setattr__(self, "duration_s", duration_s)
        object.__setattr__(self, "segments", sorted_segments)
        object.__setattr__(self, "model_name", model_name)
        object.__setattr__(self, "metadata", MappingProxyType(metadata_copy))

    @property
    def speakers(self) -> tuple[str, ...]:
        """Return unique speaker labels ordered by first appearance."""
        seen: dict[str, None] = {}
        for seg in self.segments:
            seen.setdefault(seg.speaker, None)
        return tuple(seen.keys())

    @property
    def num_speakers(self) -> int:
        """Return the number of unique speakers."""
        return len(self.speakers)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the diarization result to a JSON-friendly dictionary."""
        return {
            "schema_version": SCHEMA_VERSION,
            "source_name": self.source_name,
            "duration_s": round(self.duration_s, 3),
            "model_name": self.model_name,
            "num_speakers": self.num_speakers,
            "speakers": list(self.speakers),
            "segments": [seg.to_dict() for seg in self.segments],
            "metadata": dict(self.metadata),
        }

    def to_json(self, indent: int | None = 2) -> str:
        """Serialize the diarization result to a UTF-8 JSON string."""
        return json.dumps(
            self.to_dict(),
            indent=indent,
            ensure_ascii=False,
            allow_nan=False,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DiarizationResult:
        """Deserialize and validate a ``DiarizationResult`` from a mapping."""
        if not isinstance(data, Mapping):
            raise SchemaError("DiarizationResult payload must be a mapping")

        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise SchemaVersionError(
                f"Unsupported schema_version {version!r}; expected {SCHEMA_VERSION!r}"
            )

        for required_key in ("source_name", "duration_s", "segments", "model_name"):
            if required_key not in data:
                raise SchemaError(f"Missing required field: {required_key}")

        raw_segments = data["segments"]
        if not isinstance(raw_segments, list | tuple):
            raise SchemaError("segments must be a list or tuple")

        segments = tuple(SpeakerSegment.from_dict(item) for item in raw_segments)
        metadata = data.get("metadata", {})
        if metadata is None:
            metadata = {}

        return cls(
            source_name=data["source_name"],
            duration_s=data["duration_s"],
            segments=segments,
            model_name=data["model_name"],
            metadata=metadata,
        )

    @classmethod
    def from_json(cls, raw: str) -> DiarizationResult:
        """Deserialize and validate a ``DiarizationResult`` from a JSON string."""
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SchemaError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(parsed, Mapping):
            raise SchemaError("Top-level JSON value must be an object")
        return cls.from_dict(parsed)
