"""Tests for NemotronDiarizer and NeMo output parsing."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nemotron3_diarization.audio import PreparedAudio
from nemotron3_diarization.diarizer import (
    DiarizationInferenceError,
    DiarizationParseError,
    DiarizerConfig,
    NemoNotInstalledError,
    NemotronDiarizer,
    StreamingConfig,
    parse_diarize_output,
)
from nemotron3_diarization.schema import SpeakerSegment


def test_parse_diarize_output_matches_probe_format() -> None:
    lines = [
        "0.690 1.150 speaker_0",
        "  ",
        "1.860 2.850 speaker_0",
        "2.500 3.750 speaker_1",
    ]
    segments = parse_diarize_output(lines)
    assert segments == (
        SpeakerSegment(0.69, 1.15, "speaker_0", None),
        SpeakerSegment(1.86, 2.85, "speaker_0", None),
        SpeakerSegment(2.5, 3.75, "speaker_1", None),
    )


@pytest.mark.parametrize(
    "bad_lines",
    [
        ["0.690 1.150"],
        ["0.690 1.150 speaker_0 0.9"],
        ["abc 1.150 speaker_0"],
        ["2.000 1.000 speaker_0"],
        ["-0.500 1.000 speaker_0"],
    ],
)
def test_parse_diarize_output_rejects_malformed_lines(bad_lines: list[str]) -> None:
    with pytest.raises(DiarizationParseError):
        parse_diarize_output(bad_lines)


def test_config_validation() -> None:
    with pytest.raises(ValueError):
        DiarizerConfig(model_name="   ")
    with pytest.raises(ValueError):
        DiarizerConfig(batch_size=0)
    with pytest.raises(ValueError):
        DiarizerConfig(merge_gap_s=-0.1)
    with pytest.raises(ValueError):
        StreamingConfig(chunk_len=-1)


class _FakeSortformerModules:
    def __init__(self) -> None:
        self.chunk_len = 264
        self.chunk_right_context = 0
        self.fifo_len = 0
        self.spkcache_len = 264
        self.spkcache_update_period = 264


class _FakeModel:
    def __init__(self, output: Any) -> None:
        self.sortformer_modules = _FakeSortformerModules()
        self.checked_streaming = False
        self.calls: list[dict[str, Any]] = []
        self._output = output

    def _check_streaming_parameters(self) -> None:
        self.checked_streaming = True

    def diarize(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self._output


def test_nemotron_diarizer_end_to_end_with_fake_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_wav = tmp_path / "prep.wav"
    fake_wav.write_bytes(b"RIFF")

    @contextmanager
    def _fake_prepared_audio(
        src: str | Path,
        *,
        tmp_dir: Path | None = None,
    ) -> Iterator[PreparedAudio]:
        _ = (src, tmp_dir)
        yield PreparedAudio(wav_path=fake_wav, duration_s=10.0, source_name="call.mp3")

    monkeypatch.setattr("nemotron3_diarization.diarizer.prepared_audio", _fake_prepared_audio)

    fake_model = _FakeModel(
        output=[
            [
                "0.500 1.500 speaker_0",
                "1.700 3.000 speaker_0",
                "2.500 4.000 speaker_1",
            ]
        ]
    )
    config = DiarizerConfig(
        device="cpu",
        batch_size=2,
        streaming=StreamingConfig(chunk_len=340, chunk_right_context=40),
        merge_gap_s=0.3,
    )
    diarizer = NemotronDiarizer(config=config, _model=fake_model)
    # Apply streaming config explicitly when _model is injected
    diarizer._resolved_device = None
    result = diarizer.diarize(tmp_path / "call.mp3")

    assert fake_model.checked_streaming is True
    assert fake_model.sortformer_modules.chunk_len == 340
    assert fake_model.sortformer_modules.chunk_right_context == 40
    assert fake_model.calls == [
        {"audio": [str(fake_wav)], "batch_size": 2, "verbose": False}
    ]
    assert result.source_name == "call.mp3"
    assert result.duration_s == 10.0
    assert result.speakers == ("speaker_0", "speaker_1")
    assert result.segments == (
        SpeakerSegment(0.5, 3.0, "speaker_0", None),
        SpeakerSegment(2.5, 4.0, "speaker_1", None),
    )


def test_nemotron_diarizer_inference_error_wrapped(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_wav = tmp_path / "prep.wav"
    fake_wav.write_bytes(b"RIFF")

    @contextmanager
    def _fake_prepared_audio(
        src: str | Path,
        *,
        tmp_dir: Path | None = None,
    ) -> Iterator[PreparedAudio]:
        _ = (src, tmp_dir)
        yield PreparedAudio(wav_path=fake_wav, duration_s=5.0, source_name="call.wav")

    monkeypatch.setattr("nemotron3_diarization.diarizer.prepared_audio", _fake_prepared_audio)

    def _boom(**kwargs: Any) -> Any:
        raise RuntimeError("CUDA OOM")

    fake_model = SimpleNamespace(diarize=_boom)
    diarizer = NemotronDiarizer(_model=fake_model)
    with pytest.raises(DiarizationInferenceError, match="CUDA OOM"):
        diarizer.diarize(tmp_path / "call.wav")


def test_nemotron_diarizer_raises_friendly_error_when_nemo_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import builtins

    real_import = builtins.__import__

    def _blocked_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.startswith("nemo") or name == "torch":
            raise ImportError(f"No module named {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    diarizer = NemotronDiarizer()
    with pytest.raises(NemoNotInstalledError, match=r"\.\[nemo\]"):
        diarizer.load()
