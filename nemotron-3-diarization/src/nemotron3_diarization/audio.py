"""Safe audio validation and ffmpeg-based preprocessing for speaker diarization."""

from __future__ import annotations

import logging
import math
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".wav",
        ".mp3",
        ".flac",
        ".m4a",
        ".ogg",
        ".opus",
        ".aac",
        ".wma",
        ".mp4",
        ".mkv",
        ".webm",
    }
)

_TARGET_SAMPLE_RATE = "16000"
_TARGET_CHANNELS = "1"
_TARGET_CODEC = "pcm_s16le"


class AudioPreprocessingError(Exception):
    """Base exception for audio validation and preprocessing failures."""


class AudioNotFoundError(AudioPreprocessingError):
    """Raised when the input audio path does not exist or is not a regular file."""


class UnsupportedAudioFormatError(AudioPreprocessingError):
    """Raised when the audio file extension is not supported."""


class FFmpegNotInstalledError(AudioPreprocessingError):
    """Raised when ffmpeg or ffprobe cannot be found on PATH."""


class FFmpegFailedError(AudioPreprocessingError):
    """Raised when ffmpeg or ffprobe exits with an error or times out."""


@dataclass(frozen=True, slots=True)
class PreparedAudio:
    """Normalized 16 kHz mono PCM WAV audio ready for diarization.

    Attributes:
        wav_path: Path to the temporary 16 kHz mono 16-bit PCM WAV file.
        duration_s: Duration of the audio in seconds.
        source_name: Original input filename (basename only).
    """

    wav_path: Path
    duration_s: float
    source_name: str


def validate_audio_path(path: str | os.PathLike[str]) -> Path:
    """Validate that an audio path exists, is a non-empty file, and has an allowed extension.

    Args:
        path: Path to the input audio or video file.

    Returns:
        Resolved absolute ``Path`` to the validated file.

    Raises:
        AudioNotFoundError: If the path does not exist or is not a regular file.
        UnsupportedAudioFormatError: If the file extension is not in ``ALLOWED_EXTENSIONS``.
        AudioPreprocessingError: If the file is empty.
    """
    raw_path = Path(path)
    display_name = raw_path.name or "<empty>"
    resolved = raw_path.expanduser().resolve()

    if not resolved.exists():
        raise AudioNotFoundError(f"Audio file does not exist: {display_name}")
    if not resolved.is_file():
        raise AudioNotFoundError(f"Audio path is not a regular file: {display_name}")

    suffix = resolved.suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise UnsupportedAudioFormatError(
            f"Unsupported audio extension '{suffix or '<none>'}' for file: {display_name}"
        )

    if resolved.stat().st_size <= 0:
        raise AudioPreprocessingError(f"Audio file is empty: {display_name}")

    return resolved


def ensure_ffmpeg_available() -> tuple[str, str]:
    """Ensure both ``ffmpeg`` and ``ffprobe`` are available on ``PATH``.

    Returns:
        Tuple of ``(ffmpeg_executable, ffprobe_executable)`` paths.

    Raises:
        FFmpegNotInstalledError: If either ``ffmpeg`` or ``ffprobe`` is missing.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if ffmpeg_bin is None or ffprobe_bin is None:
        raise FFmpegNotInstalledError(
            "ffmpeg and ffprobe are required on PATH. "
            "Install them via your package manager (e.g. `apt-get install ffmpeg`)."
        )
    return ffmpeg_bin, ffprobe_bin


def probe_duration(path: Path, *, timeout_s: float = 30.0) -> float:
    """Probe the duration of an audio file in seconds using ``ffprobe``.

    Args:
        path: Path to the audio file.
        timeout_s: Subprocess timeout in seconds.

    Returns:
        Duration in seconds as a positive finite float.

    Raises:
        AudioPreprocessingError: If the input path is invalid.
        FFmpegNotInstalledError: If ``ffprobe`` is not available.
        FFmpegFailedError: If ``ffprobe`` fails, times out, or returns an invalid duration.
    """
    resolved = validate_audio_path(path)
    _, ffprobe_bin = ensure_ffmpeg_available()

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(resolved),
    ]

    try:
        result = subprocess.run(  # noqa: S603
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegFailedError(
            f"ffprobe timed out after {timeout_s:.1f}s for {resolved.name}"
        ) from exc

    if result.returncode != 0:
        stderr = result.stderr.strip() or "unknown error"
        raise FFmpegFailedError(f"ffprobe failed for {resolved.name}: {stderr}")

    raw_output = result.stdout.strip()
    try:
        duration = float(raw_output)
    except ValueError as exc:
        raise FFmpegFailedError(
            f"ffprobe returned non-numeric duration for {resolved.name}: {raw_output!r}"
        ) from exc

    if not math.isfinite(duration) or duration <= 0.0:
        raise FFmpegFailedError(
            f"ffprobe returned invalid duration for {resolved.name}: {duration}"
        )

    return duration


def convert_to_wav_16k_mono(
    src: Path,
    dst: Path,
    *,
    timeout_s: float = 600.0,
) -> Path:
    """Convert an audio/video file to 16 kHz mono 16-bit PCM WAV using ``ffmpeg``.

    Args:
        src: Input audio/video file path.
        dst: Destination ``.wav`` file path whose parent directory must already exist.
        timeout_s: Subprocess timeout in seconds.

    Returns:
        Resolved ``Path`` to the generated WAV file.

    Raises:
        AudioPreprocessingError: If ``src`` is invalid or ``dst`` is not a ``.wav`` path
            inside an existing directory.
        FFmpegNotInstalledError: If ``ffmpeg`` is not available.
        FFmpegFailedError: If ``ffmpeg`` fails, times out, or produces an empty file.
    """
    resolved_src = validate_audio_path(src)
    ffmpeg_bin, _ = ensure_ffmpeg_available()

    resolved_dst = dst.expanduser().resolve()
    if resolved_dst.suffix.lower() != ".wav":
        raise UnsupportedAudioFormatError(
            f"Destination file must have a .wav extension: {resolved_dst.name}"
        )
    if not resolved_dst.parent.is_dir():
        raise AudioPreprocessingError(
            f"Destination parent directory does not exist for: {resolved_dst.name}"
        )

    cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(resolved_src),
        "-vn",
        "-ac",
        _TARGET_CHANNELS,
        "-ar",
        _TARGET_SAMPLE_RATE,
        "-c:a",
        _TARGET_CODEC,
        str(resolved_dst),
    ]

    logger.debug("Running ffmpeg conversion for %s", resolved_src.name)
    try:
        result = subprocess.run(  # noqa: S603
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegFailedError(
            f"ffmpeg timed out after {timeout_s:.1f}s for {resolved_src.name}"
        ) from exc

    if result.returncode != 0:
        stderr = result.stderr.strip() or "unknown error"
        raise FFmpegFailedError(f"ffmpeg failed for {resolved_src.name}: {stderr}")

    if not resolved_dst.is_file() or resolved_dst.stat().st_size <= 0:
        raise FFmpegFailedError(
            f"ffmpeg did not produce a valid output file for {resolved_src.name}"
        )

    return resolved_dst


@contextmanager
def prepared_audio(
    src: str | os.PathLike[str],
    *,
    tmp_dir: Path | None = None,
) -> Iterator[PreparedAudio]:
    """Validate and convert an audio file to a temporary 16 kHz mono WAV.

    The temporary directory containing the converted WAV file is always removed when
    exiting the context manager, including when an exception is raised.

    Args:
        src: Input audio or video file path.
        tmp_dir: Optional parent directory for the private temporary directory.

    Yields:
        A ``PreparedAudio`` instance pointing to the converted WAV file.
    """
    resolved_src = validate_audio_path(src)
    duration_s = probe_duration(resolved_src)
    source_name = resolved_src.name

    with tempfile.TemporaryDirectory(prefix="nemotron3_diar_", dir=tmp_dir) as raw_tmp_dir:
        dst = Path(raw_tmp_dir) / "audio_16k_mono.wav"
        wav_path = convert_to_wav_16k_mono(resolved_src, dst)
        yield PreparedAudio(
            wav_path=wav_path,
            duration_s=duration_s,
            source_name=source_name,
        )
