"""Command-line interface for nemotron3-diarization."""

from __future__ import annotations

import argparse
import logging
import math
import os
import sys
import tempfile
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from nemotron3_diarization.audio import AudioPreprocessingError, validate_audio_path
from nemotron3_diarization.diarizer import (
    DEFAULT_MODEL_ID,
    DiarizerConfig,
    DiarizerError,
    ModelLoadError,
    NemoNotInstalledError,
    NemotronDiarizer,
)
from nemotron3_diarization.overlap import merge_adjacent, speaker_stats, summarize
from nemotron3_diarization.schema import DiarizationResult, SchemaError

EXIT_SUCCESS = 0
EXIT_USAGE_ERROR = 2
EXIT_AUDIO_ERROR = 3
EXIT_MODEL_ERROR = 4
EXIT_INFERENCE_ERROR = 5


class DiarizerProtocol(Protocol):
    """Minimal protocol for diarizer instances used by the CLI."""

    def diarize(self, audio_path: str | os.PathLike[str]) -> DiarizationResult:
        """Run diarization on ``audio_path`` and return a ``DiarizationResult``."""


class CliValidationError(ValueError):
    """Raised when CLI arguments or output paths fail validation."""


def create_diarizer(config: DiarizerConfig) -> DiarizerProtocol:
    """Factory function for constructing a diarizer instance (monkeypatchable in tests)."""
    return NemotronDiarizer(config=config)


def build_parser() -> argparse.ArgumentParser:
    """Construct the ``nemotron3-diarize`` argument parser."""
    parser = argparse.ArgumentParser(
        prog="nemotron3-diarize",
        description="Run speaker diarization using NVIDIA Nemotron-3-Diarization.",
    )
    parser.add_argument(
        "audio",
        help="Path to the input audio or video file.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output .json file path (writes to stdout if omitted).",
    )
    parser.add_argument(
        "--device",
        choices=("auto", "cuda", "cpu"),
        default="auto",
        help="Target inference device (default: auto).",
    )
    parser.add_argument(
        "--model-path",
        default=None,
        help="Optional local .nemo model checkpoint file.",
    )
    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.0,
        help="Merge same-speaker segments separated by at most SECONDS (default: 0).",
    )
    parser.add_argument(
        "--min-segment",
        type=float,
        default=0.0,
        help="Drop segments shorter than SECONDS after merging (default: 0).",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print human-readable diarization metrics to stderr.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing output file.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging and print tracebacks on error.",
    )
    return parser


def _configure_logging(verbose: bool) -> None:
    """Configure library logging to stderr only."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
        force=True,
    )


def _validate_numeric_flag(value: float, name: str) -> float:
    """Ensure a numeric CLI option is finite and non-negative."""
    if not math.isfinite(value) or value < 0.0:
        raise CliValidationError(f"{name} must be finite and >= 0, got {value}")
    return value


def _validate_output_path(raw_output: str, *, force: bool) -> Path:
    """Validate the ``-o/--output`` path before running inference."""
    out_path = Path(raw_output).expanduser().resolve()
    if out_path.suffix.lower() != ".json":
        raise CliValidationError(
            f"Output path must end with .json, got: {out_path.name}"
        )
    if not out_path.parent.is_dir():
        raise CliValidationError(
            f"Output parent directory does not exist for: {out_path.name}"
        )
    if out_path.exists() and not force:
        raise CliValidationError(
            f"Output file already exists (use --force to overwrite): {out_path.name}"
        )
    return out_path


def _validate_model_path(raw_model_path: str) -> Path:
    """Validate a local ``.nemo`` checkpoint path."""
    model_path = Path(raw_model_path).expanduser().resolve()
    if not model_path.exists() or not model_path.is_file():
        raise CliValidationError(f"Model file not found: {model_path.name}")
    if model_path.suffix.lower() != ".nemo":
        raise CliValidationError(
            f"Expected a .nemo model file, got: {model_path.suffix or '<none>'}"
        )
    return model_path


def _write_atomic_text(dst: Path, content: str) -> None:
    """Write ``content`` to ``dst`` atomically using a temporary file in ``dst.parent``."""
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dst.parent,
            prefix=f".{dst.stem}_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
        os.replace(tmp_path, dst)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _format_summary(result: DiarizationResult) -> str:
    """Render a human-readable summary table for stderr."""
    metrics = summarize(result)
    stats = speaker_stats(result)
    lines = [
        f"Summary for {result.source_name} ({result.duration_s:.2f}s):",
        f"  Speakers: {result.num_speakers} | Turns: {len(result.segments)}",
        (
            f"  Speech: {metrics.speech_time_s:.2f}s ({metrics.speech_ratio:.1%}) | "
            f"Silence: {metrics.silence_time_s:.2f}s"
        ),
        (
            f"  Overlap: {metrics.overlap_time_s:.2f}s ({metrics.overlap_ratio:.1%}) "
            f"across {metrics.num_overlap_regions} region(s)"
        ),
    ]
    for speaker, spk_stat in stats.items():
        lines.append(
            f"  - {speaker}: {spk_stat.talk_time_s:.2f}s "
            f"({spk_stat.num_turns} turns, {spk_stat.share_of_speech:.1%} of speech)"
        )
    return "\n".join(lines)


def _error_exit_code(exc: BaseException) -> int:
    """Map known exceptions to documented CLI exit codes."""
    if isinstance(exc, CliValidationError | SchemaError | ValueError):
        return EXIT_USAGE_ERROR
    if isinstance(exc, AudioPreprocessingError):
        return EXIT_AUDIO_ERROR
    if isinstance(exc, NemoNotInstalledError | ModelLoadError):
        return EXIT_MODEL_ERROR
    if isinstance(exc, DiarizerError | OSError):
        return EXIT_INFERENCE_ERROR
    return EXIT_INFERENCE_ERROR


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``nemotron3-diarize``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    try:
        merge_gap = _validate_numeric_flag(args.merge_gap, "--merge-gap")
        min_segment = _validate_numeric_flag(args.min_segment, "--min-segment")
        out_path = (
            _validate_output_path(args.output, force=args.force)
            if args.output is not None
            else None
        )
        model_name = (
            str(_validate_model_path(args.model_path))
            if args.model_path is not None
            else DEFAULT_MODEL_ID
        )
        audio_path = validate_audio_path(args.audio)

        device = None if args.device == "auto" else args.device
        config = DiarizerConfig(
            model_name=model_name,
            device=device,
            verbose=args.verbose,
        )
        diarizer = create_diarizer(config)
        result = diarizer.diarize(audio_path)

        if merge_gap > 0.0 or min_segment > 0.0:
            merged_segments = tuple(
                merge_adjacent(
                    result.segments,
                    max_gap_s=merge_gap,
                    min_duration_s=min_segment,
                )
            )
            result = DiarizationResult(
                source_name=result.source_name,
                duration_s=result.duration_s,
                segments=merged_segments,
                model_name=result.model_name,
                metadata=result.metadata,
            )

        payload = result.to_json() + "\n"
        if out_path is not None:
            _write_atomic_text(out_path, payload)
        else:
            sys.stdout.write(payload)

        if args.summary:
            sys.stderr.write(_format_summary(result) + "\n")

        return EXIT_SUCCESS
    except Exception as exc:
        code = _error_exit_code(exc)
        sys.stderr.write(f"Error: {exc}\n")
        if args.verbose:
            traceback.print_exc(file=sys.stderr)
        return code
