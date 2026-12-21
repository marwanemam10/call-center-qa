"""Tests for audio validation and ffmpeg preprocessing."""

from __future__ import annotations

import shutil
import subprocess
import sys
import wave
from pathlib import Path

import pytest  # type: ignore[import-not-found]

# Support both flat and ``src``-layout checkouts when tests are run directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
for source_root in (PROJECT_ROOT, PROJECT_ROOT / "src"):
    if source_root.is_dir() and str(source_root) not in sys.path:
        sys.path.insert(0, str(source_root))

from nemotron3_diarization.audio import (  # noqa: E402  pyright: ignore[reportMissingImports]
    AudioNotFoundError,
    AudioPreprocessingError,
    PreparedAudio,
    UnsupportedAudioFormatError,
    prepared_audio,
    validate_audio_path,
)

FFMPEG_MISSING = shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None


def test_validate_audio_path_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.wav"
    with pytest.raises(AudioNotFoundError):
        validate_audio_path(missing)


def test_validate_audio_path_directory(tmp_path: Path) -> None:
    with pytest.raises(AudioNotFoundError):
        validate_audio_path(tmp_path)


def test_validate_audio_path_bad_extension(tmp_path: Path) -> None:
    bad_file = tmp_path / "notes.txt"
    bad_file.write_text("hello", encoding="utf-8")
    with pytest.raises(UnsupportedAudioFormatError):
        validate_audio_path(bad_file)


def test_validate_audio_path_empty_file(tmp_path: Path) -> None:
    empty_wav = tmp_path / "empty.wav"
    empty_wav.write_bytes(b"")
    with pytest.raises(AudioPreprocessingError):
        validate_audio_path(empty_wav)


def test_validate_audio_path_error_does_not_leak_full_path(tmp_path: Path) -> None:
    secret_dir = tmp_path / "secret_parent_folder"
    secret_dir.mkdir()
    missing = secret_dir / "missing.wav"
    with pytest.raises(AudioNotFoundError) as exc_info:
        validate_audio_path(missing)
    assert "secret_parent_folder" not in str(exc_info.value)
    assert "missing.wav" in str(exc_info.value)


def _generate_sine_wav(dst: Path, duration_s: float = 1.0) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    assert ffmpeg_bin is not None
    subprocess.run(  # noqa: S603
        [
            ffmpeg_bin,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_s}",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(dst),
        ],
        check=True,
    )


@pytest.mark.skipif(FFMPEG_MISSING, reason="ffmpeg/ffprobe not installed")
def test_prepared_audio_converts_and_cleans_up(tmp_path: Path) -> None:
    src = tmp_path / "tone.wav"
    _generate_sine_wav(src, duration_s=1.0)

    captured: PreparedAudio | None = None
    with prepared_audio(src, tmp_dir=tmp_path) as audio:
        captured = audio
        assert audio.source_name == "tone.wav"
        assert audio.duration_s == pytest.approx(1.0, abs=0.1)
        assert audio.wav_path.is_file()

        with wave.open(str(audio.wav_path), "rb") as wf:
            assert wf.getframerate() == 16000
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2

    assert captured is not None
    assert not captured.wav_path.exists()
    assert not captured.wav_path.parent.exists()


@pytest.mark.skipif(FFMPEG_MISSING, reason="ffmpeg/ffprobe not installed")
def test_prepared_audio_cleans_up_on_exception(tmp_path: Path) -> None:
    src = tmp_path / "tone.wav"
    _generate_sine_wav(src, duration_s=1.0)

    captured: PreparedAudio | None = None
    with pytest.raises(RuntimeError, match="boom"), prepared_audio(src, tmp_dir=tmp_path) as audio:
        captured = audio
        assert audio.wav_path.exists()
        raise RuntimeError("boom")

    assert captured is not None
    assert not captured.wav_path.exists()
    assert not captured.wav_path.parent.exists()


@pytest.mark.skipif(FFMPEG_MISSING, reason="ffmpeg/ffprobe not installed")
def test_prepared_audio_weird_filename_with_leading_dash_and_spaces(tmp_path: Path) -> None:
    src = tmp_path / "-weird name.wav"
    _generate_sine_wav(src, duration_s=1.0)

    with prepared_audio(src, tmp_dir=tmp_path) as audio:
        assert audio.source_name == "-weird name.wav"
        assert audio.wav_path.is_file()
        assert audio.duration_s == pytest.approx(1.0, abs=0.1)
