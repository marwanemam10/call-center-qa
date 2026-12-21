"""Tests for the nemotron3-diarize CLI."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from nemotron3_diarization import cli
from nemotron3_diarization.diarizer import (
    DiarizationInferenceError,
    DiarizationParseError,
    DiarizerConfig,
    ModelLoadError,
    NemoNotInstalledError,
)
from nemotron3_diarization.schema import DiarizationResult
from tests.conftest import FakeDiarizer


def test_cli_stdout_success(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tiny_wav: Path,
    fake_diarizer: FakeDiarizer,
) -> None:
    monkeypatch.setattr(cli, "create_diarizer", lambda cfg: fake_diarizer)
    code = cli.main([str(tiny_wav)])

    assert code == cli.EXIT_SUCCESS
    captured = capsys.readouterr()
    parsed = DiarizationResult.from_json(captured.out)
    assert parsed.source_name == "sample.wav"
    assert len(parsed.segments) == 3
    assert captured.err == ""


def test_cli_file_output_and_force_overwrite(
    monkeypatch: pytest.MonkeyPatch,
    tiny_wav: Path,
    fake_diarizer: FakeDiarizer,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(cli, "create_diarizer", lambda cfg: fake_diarizer)
    out_file = tmp_path / "out.json"

    assert cli.main([str(tiny_wav), "-o", str(out_file)]) == cli.EXIT_SUCCESS
    assert out_file.is_file()
    DiarizationResult.from_json(out_file.read_text(encoding="utf-8"))

    # Without --force, existing file must not be overwritten
    out_file.write_text("sentinel", encoding="utf-8")
    assert cli.main([str(tiny_wav), "-o", str(out_file)]) == cli.EXIT_USAGE_ERROR
    assert out_file.read_text(encoding="utf-8") == "sentinel"

    # With --force, existing file is overwritten
    assert cli.main([str(tiny_wav), "-o", str(out_file), "--force"]) == cli.EXIT_SUCCESS
    rebuilt = DiarizationResult.from_json(out_file.read_text(encoding="utf-8"))
    assert rebuilt.source_name == "sample.wav"


def test_cli_validation_and_audio_errors(
    tiny_wav: Path,
    tmp_path: Path,
) -> None:
    # Non-.json output
    assert cli.main([str(tiny_wav), "-o", str(tmp_path / "out.txt")]) == cli.EXIT_USAGE_ERROR
    # Missing input
    assert cli.main([str(tmp_path / "missing.wav")]) == cli.EXIT_AUDIO_ERROR
    # Unsupported extension
    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hi", encoding="utf-8")
    assert cli.main([str(bad_ext)]) == cli.EXIT_AUDIO_ERROR


@pytest.mark.parametrize(
    ("exc", "expected_code"),
    [
        (NemoNotInstalledError("no nemo"), cli.EXIT_MODEL_ERROR),
        (ModelLoadError("bad weights"), cli.EXIT_MODEL_ERROR),
        (DiarizationInferenceError("oom"), cli.EXIT_INFERENCE_ERROR),
        (DiarizationParseError("bad line"), cli.EXIT_INFERENCE_ERROR),
    ],
)
def test_cli_maps_custom_exceptions_to_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
    tiny_wav: Path,
    exc: Exception,
    expected_code: int,
) -> None:
    monkeypatch.setattr(cli, "create_diarizer", lambda cfg: FakeDiarizer(error=exc))
    assert cli.main([str(tiny_wav)]) == expected_code


def test_cli_atomic_write_cleans_up_on_failure(
    monkeypatch: pytest.MonkeyPatch,
    tiny_wav: Path,
    fake_diarizer: FakeDiarizer,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(cli, "create_diarizer", lambda cfg: fake_diarizer)

    def _fail_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        _ = (src, dst)
        raise OSError("simulated disk full")

    monkeypatch.setattr(cli.os, "replace", _fail_replace)

    out_dir = tmp_path / "out_dir"
    out_dir.mkdir()
    out_file = out_dir / "result.json"

    code = cli.main([str(tiny_wav), "-o", str(out_file)])
    assert code == cli.EXIT_INFERENCE_ERROR
    assert not out_file.exists()
    assert list(out_dir.iterdir()) == []


def test_cli_merge_gap_and_summary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tiny_wav: Path,
    fake_diarizer: FakeDiarizer,
) -> None:
    seen_configs: list[DiarizerConfig] = []

    def _factory(cfg: DiarizerConfig) -> FakeDiarizer:
        seen_configs.append(cfg)
        return fake_diarizer

    monkeypatch.setattr(cli, "create_diarizer", _factory)

    code = cli.main([str(tiny_wav), "--merge-gap", "0.3", "--summary", "--device", "cpu"])
    assert code == cli.EXIT_SUCCESS
    assert seen_configs[0].device == "cpu"

    captured = capsys.readouterr()
    parsed = DiarizationResult.from_json(captured.out)
    # 0.0-2.0 and 2.2-4.0 for speaker_0 merge into 0.0-4.0 -> 2 segments total
    assert len(parsed.segments) == 2
    assert "Summary for sample.wav" in captured.err
