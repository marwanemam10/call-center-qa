"""Core diarization wrapper around NeMo's SortformerEncLabelModel."""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nemotron3_diarization.audio import prepared_audio
from nemotron3_diarization.overlap import merge_adjacent
from nemotron3_diarization.schema import DiarizationResult, SchemaError, SpeakerSegment

logger = logging.getLogger(__name__)

DEFAULT_MODEL_ID = "nvidia/Nemotron-3-Diarization"

_STREAMING_FIELDS = (
    "chunk_len",
    "chunk_right_context",
    "fifo_len",
    "spkcache_len",
    "spkcache_update_period",
)


class DiarizerError(Exception):
    """Base exception for Nemotron diarization failures."""


class NemoNotInstalledError(DiarizerError):
    """Raised when ``nemo-toolkit[asr]`` or ``torch`` is not installed."""


class ModelLoadError(DiarizerError):
    """Raised when loading or configuring the NeMo diarization model fails."""


class DiarizationInferenceError(DiarizerError):
    """Raised when ``diar_model.diarize()`` fails at runtime."""


class DiarizationParseError(DiarizerError):
    """Raised when raw diarization output lines cannot be parsed."""


@dataclass(frozen=True, slots=True)
class StreamingConfig:
    """Optional streaming parameters on ``diar_model.sortformer_modules``.

    Any field left as ``None`` keeps the model's pretrained default value.
    """

    chunk_len: int | None = None
    chunk_right_context: int | None = None
    fifo_len: int | None = None
    spkcache_len: int | None = None
    spkcache_update_period: int | None = None

    def __post_init__(self) -> None:
        for field_name in _STREAMING_FIELDS:
            val = getattr(self, field_name)
            if val is not None and (isinstance(val, bool) or not isinstance(val, int) or val < 0):
                raise ValueError(f"{field_name} must be a non-negative integer, got {val!r}")


@dataclass(frozen=True, slots=True)
class DiarizerConfig:
    """Configuration for ``NemotronDiarizer``.

    Authentication for gated Hugging Face models is read exclusively by
    ``huggingface_hub`` / NeMo from the ``HF_TOKEN`` environment variable or an
    existing ``huggingface-cli login`` session.
    """

    model_name: str = DEFAULT_MODEL_ID
    device: str | None = None
    batch_size: int = 1
    verbose: bool = False
    streaming: StreamingConfig | None = None
    merge_gap_s: float | None = None
    min_segment_duration_s: float = 0.0

    def __post_init__(self) -> None:
        if not self.model_name.strip():
            raise ValueError("model_name must be a non-empty string")
        if isinstance(self.batch_size, bool) or self.batch_size < 1:
            raise ValueError(f"batch_size must be >= 1, got {self.batch_size}")
        if self.device is not None and not self.device.strip():
            raise ValueError("device must be None or a non-empty device string")
        if self.merge_gap_s is not None and (
            not math.isfinite(self.merge_gap_s) or self.merge_gap_s < 0.0
        ):
            raise ValueError(f"merge_gap_s must be finite and >= 0, got {self.merge_gap_s}")
        if not math.isfinite(self.min_segment_duration_s) or self.min_segment_duration_s < 0.0:
            raise ValueError(
                f"min_segment_duration_s must be finite and >= 0, got {self.min_segment_duration_s}"
            )


def parse_diarize_output(raw_lines: Sequence[str]) -> tuple[SpeakerSegment, ...]:
    """Parse raw string segments emitted by ``SortformerEncLabelModel.diarize()``.

    Based on verified runtime output, each item is a whitespace-delimited string of
    three tokens: ``"<start_s> <end_s> <speaker_label>"`` (e.g.
    ``"0.690 1.150 speaker_0"``). Confidence is not emitted by the model and is set
    to ``None``.

    Args:
        raw_lines: Sequence of segment strings for a single audio file.

    Returns:
        Tuple of validated ``SpeakerSegment`` instances.

    Raises:
        DiarizationParseError: If any non-empty line does not match the expected format.
    """
    segments: list[SpeakerSegment] = []
    for idx, raw_line in enumerate(raw_lines):
        if not isinstance(raw_line, str):
            raise DiarizationParseError(
                f"Expected string segment at index {idx}, got {type(raw_line).__name__}"
            )
        stripped = raw_line.strip()
        if not stripped:
            continue

        parts = stripped.split()
        if len(parts) != 3:
            raise DiarizationParseError(
                f"Expected 3 whitespace-separated tokens at index {idx}, got {len(parts)}: "
                f"{stripped!r}"
            )

        start_str, end_str, speaker = parts
        try:
            start = float(start_str)
            end = float(end_str)
        except ValueError as exc:
            raise DiarizationParseError(
                f"Invalid timestamps at index {idx}: {stripped!r}"
            ) from exc

        try:
            segments.append(
                SpeakerSegment(
                    start=start,
                    end=end,
                    speaker=speaker,
                    confidence=None,
                )
            )
        except SchemaError as exc:
            raise DiarizationParseError(
                f"Invalid segment values at index {idx} ({stripped!r}): {exc}"
            ) from exc

    return tuple(segments)


def _apply_streaming_config(model: Any, streaming: StreamingConfig) -> None:
    """Apply non-None streaming overrides to ``model.sortformer_modules``."""
    if not hasattr(model, "sortformer_modules"):
        raise ModelLoadError("Loaded model does not expose 'sortformer_modules'")

    modules = model.sortformer_modules
    updated = False
    for field_name in _STREAMING_FIELDS:
        value = getattr(streaming, field_name)
        if value is not None:
            if not hasattr(modules, field_name):
                raise ModelLoadError(
                    f"sortformer_modules does not have attribute {field_name!r}"
                )
            setattr(modules, field_name, value)
            updated = True

    if updated and hasattr(model, "_check_streaming_parameters"):
        model._check_streaming_parameters()


class NemotronDiarizer:
    """Speaker diarizer backed by ``nvidia/Nemotron-3-Diarization`` via NeMo.

    The underlying model is loaded lazily on first use (or explicitly via :meth:`load`).
    """

    def __init__(
        self,
        config: DiarizerConfig | None = None,
        *,
        _model: Any | None = None,
    ) -> None:
        self._config = config or DiarizerConfig()
        self._model: Any | None = _model
        self._resolved_device: str | None = self._config.device

    @property
    def config(self) -> DiarizerConfig:
        """Return the active diarizer configuration."""
        return self._config

    @property
    def is_loaded(self) -> bool:
        """Return ``True`` if the underlying model is currently loaded."""
        return self._model is not None

    def load(self) -> None:
        """Load and configure the NeMo ``SortformerEncLabelModel`` if not already loaded."""
        if self._model is not None:
            return

        try:
            import torch  # type: ignore[import-not-found]
            from nemo.collections.asr.models import (  # type: ignore[import-not-found]
                SortformerEncLabelModel,
            )
        except ImportError as exc:
            raise NemoNotInstalledError(
                "NeMo ASR toolkit and PyTorch are required for inference. "
                "Install with: pip install -e '.[nemo]'"
            ) from exc

        device = self._config.device
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"

        logger.info("Loading diarization model %s on device=%s", self._config.model_name, device)
        try:
            model = SortformerEncLabelModel.from_pretrained(self._config.model_name)
            model.eval()
            if hasattr(model, "to"):
                model = model.to(device)
            if self._config.streaming is not None:
                _apply_streaming_config(model, self._config.streaming)
        except ModelLoadError:
            raise
        except Exception as exc:
            raise ModelLoadError(
                f"Failed to load diarization model {self._config.model_name!r}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

        self._model = model
        self._resolved_device = device

    def diarize(
        self,
        audio_path: str | os.PathLike[str],
        *,
        tmp_dir: Path | None = None,
    ) -> DiarizationResult:
        """Run speaker diarization on an audio or video file.

        The input is validated and converted to a temporary 16 kHz mono WAV via
        :func:`nemotron3_diarization.audio.prepared_audio`, which is always cleaned up
        when this method returns or raises.

        Args:
            audio_path: Path to the input audio or video file.
            tmp_dir: Optional parent directory for temporary preprocessed audio.

        Returns:
            Validated :class:`nemotron3_diarization.schema.DiarizationResult`.

        Raises:
            DiarizerError: On model load, inference, or output parsing failure.
            AudioPreprocessingError: On invalid input audio or ffmpeg failure.
        """
        self.load()
        assert self._model is not None  # noqa: S101

        if self._config.streaming is not None and self._resolved_device is None:
            _apply_streaming_config(self._model, self._config.streaming)

        with prepared_audio(audio_path, tmp_dir=tmp_dir) as prep:
            logger.info(
                "Running diarization on %s (duration=%.2fs)",
                prep.source_name,
                prep.duration_s,
            )
            try:
                raw_out = self._model.diarize(
                    audio=[str(prep.wav_path)],
                    batch_size=self._config.batch_size,
                    verbose=self._config.verbose,
                )
            except Exception as exc:
                raise DiarizationInferenceError(
                    f"Diarization inference failed for {prep.source_name}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

            if (
                not isinstance(raw_out, Sequence)
                or isinstance(raw_out, str | bytes)
                or len(raw_out) == 0
            ):
                raise DiarizationParseError(
                    f"Unexpected diarize() return value: {type(raw_out).__name__}"
                )

            first_item = raw_out[0]
            if not isinstance(first_item, Sequence) or isinstance(first_item, str | bytes):
                raise DiarizationParseError(
                    f"Unexpected diarize()[0] type: {type(first_item).__name__}"
                )

            segments = parse_diarize_output(first_item)
            if self._config.merge_gap_s is not None or self._config.min_segment_duration_s > 0.0:
                segments = tuple(
                    merge_adjacent(
                        segments,
                        max_gap_s=self._config.merge_gap_s or 0.0,
                        min_duration_s=self._config.min_segment_duration_s,
                    )
                )

            metadata: dict[str, str] = {}
            if self._resolved_device is not None:
                metadata["device"] = self._resolved_device

            return DiarizationResult(
                source_name=prep.source_name,
                duration_s=prep.duration_s,
                segments=segments,
                model_name=self._config.model_name,
                metadata=metadata,
            )
