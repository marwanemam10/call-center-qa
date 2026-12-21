"""Shared pytest fixtures for nemotron3-diarization tests."""

from __future__ import annotations

import os
import wave
from pathlib import Path

import pytest

from nemotron3_diarization.schema import DiarizationResult, SpeakerSegment


class FakeDiarizer:
    """Configurable fake diarizer for testing the CLI without NeMo or a GPU."""

    def __init__(
        self,
        *,
        segments: tuple[SpeakerSegment, ...] | None = None,
        error: Exception | None = None,
        duration_s: float = 10.0,
    ) -> None:
        self.segments = segments or (
            SpeakerSegment(0.0, 2.0, "speaker_0"),
            SpeakerSegment(2.2, 4.0, "speaker_0"),
            SpeakerSegment(3.5, 6.0, "speaker_1"),
        )
        self.error = error
        self.duration_s = duration_s
        self.calls: list[Path] = []

    def diarize(self, audio_path: str | os.PathLike[str]) -> DiarizationResult:
        path = Path(audio_path)
        self.calls.append(path)
        if self.error is not None:
            raise self.error
        return DiarizationResult(
            source_name=path.name,
            duration_s=self.duration_s,
            segments=self.segments,
            model_name="fake-nemotron3",
        )


@pytest.fixture
def tiny_wav(tmp_path: Path) -> Path:
    """Create a valid 1-second 16 kHz mono 16-bit PCM WAV file using stdlib wave."""
    wav_path = tmp_path / "sample.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 16000)
    return wav_path


@pytest.fixture
def fake_diarizer() -> FakeDiarizer:
    """Return a default ``FakeDiarizer`` instance."""
    return FakeDiarizer()
