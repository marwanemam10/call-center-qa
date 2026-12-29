"""Unit tests for the mocked DeepInfra diarization API client."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx
import pytest

from ai.audio.diarization import diarizer
from ai.audio.diarization.diarizer import DEEPINFRA_DIARIZATION_URL, run_diarization


def _make_response(status_code: int, payload: Any = None, text: str = "") -> httpx.Response:
    request = httpx.Request("POST", DEEPINFRA_DIARIZATION_URL)
    if payload is not None:
        return httpx.Response(status_code=status_code, json=payload, request=request)
    return httpx.Response(status_code=status_code, text=text, request=request)


def test_run_diarization_missing_api_key(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFtest")
    monkeypatch.setattr(diarizer, "_load_env_file", lambda: None)
    monkeypatch.delenv("DEEPINFRA_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="DEEPINFRA_API_KEY"):
        run_diarization(str(wav))


def test_run_diarization_missing_or_empty_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")

    with pytest.raises(FileNotFoundError):
        run_diarization(str(tmp_path / "missing.wav"))

    empty = tmp_path / "empty.wav"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        run_diarization(str(empty))


def test_run_diarization_real_deepinfra_speaker_segments_shape(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFaudio")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "super-secret-test-key")

    captured: dict[str, Any] = {}

    def _fake_post(url: str, **kwargs: Any) -> httpx.Response:
        captured["url"] = url
        captured.update(kwargs)
        return _make_response(
            200,
            payload={
                "text": "",
                "segments": [],
                "words": [],
                "speaker_segments": [
                    {
                        "start": 5.190000057220459,
                        "end": 6.309999942779541,
                        "speaker": "speaker_1",
                    },
                    {
                        "start": 0.0,
                        "end": 2.8299999237060547,
                        "speaker": "speaker_0",
                    },
                ],
                "inference_status": {"runtime_ms": 545, "cost": None},
            },
        )

    monkeypatch.setattr(diarizer.httpx, "post", _fake_post)

    with caplog.at_level(logging.INFO):
        turns = run_diarization(str(wav))

    assert captured["url"] == DEEPINFRA_DIARIZATION_URL
    assert captured["headers"] == {"Authorization": "bearer super-secret-test-key"}
    assert list(captured["files"].keys()) == ["audio"]
    assert captured["timeout"] == 120.0
    assert turns == [
        {"start": 0.0, "end": 2.83, "speaker": "speaker_0"},
        {"start": 5.19, "end": 6.31, "speaker": "speaker_1"},
    ]
    assert "runtime_ms=545" in caplog.text
    assert "cost=unknown" in caplog.text
    assert "super-secret-test-key" not in caplog.text


def test_run_diarization_skips_empty_segments_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFaudio")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")

    def _fake_post(url: str, **kwargs: Any) -> httpx.Response:
        _ = (url, kwargs)
        return _make_response(
            200,
            payload={
                "segments": [],
                "diarization": [{"start": 1.234, "end": 2.567, "speaker": "speaker_0"}],
            },
        )

    monkeypatch.setattr(diarizer.httpx, "post", _fake_post)
    turns = run_diarization(str(wav))
    assert turns == [{"start": 1.23, "end": 2.57, "speaker": "speaker_0"}]


def test_run_diarization_retries_on_429_and_500(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFaudio")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")

    responses = [
        _make_response(429, text="rate limited"),
        _make_response(503, text="service unavailable"),
        _make_response(
            200,
            payload={
                "speaker_segments": [{"start": 0.0, "end": 1.5, "speaker": "speaker_0"}],
                "inference_status": {"runtime_ms": 500, "cost": 0.002},
            },
        ),
    ]
    call_count = 0
    sleeps: list[float] = []

    def _fake_post(url: str, **kwargs: Any) -> httpx.Response:
        nonlocal call_count
        _ = (url, kwargs)
        resp = responses[call_count]
        call_count += 1
        return resp

    monkeypatch.setattr(diarizer.httpx, "post", _fake_post)
    monkeypatch.setattr(diarizer.time, "sleep", sleeps.append)

    turns = run_diarization(str(wav), backoff_s=0.5)
    assert call_count == 3
    assert sleeps == [0.5, 1.0]
    assert turns == [{"start": 0.0, "end": 1.5, "speaker": "speaker_0"}]


def test_run_diarization_retries_on_transport_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFaudio")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")

    call_count = 0
    sleeps: list[float] = []

    def _fake_post(url: str, **kwargs: Any) -> httpx.Response:
        nonlocal call_count
        _ = (url, kwargs)
        call_count += 1
        if call_count == 1:
            raise httpx.ConnectError("connection reset")
        if call_count == 2:
            raise httpx.ReadTimeout("read timed out")
        return _make_response(
            200,
            payload={"speaker_segments": [{"start": 0.5, "end": 1.25, "speaker": "speaker_0"}]},
        )

    monkeypatch.setattr(diarizer.httpx, "post", _fake_post)
    monkeypatch.setattr(diarizer.time, "sleep", sleeps.append)

    turns = run_diarization(str(wav), backoff_s=0.25)
    assert call_count == 3
    assert sleeps == [0.25, 0.5]
    assert turns == [{"start": 0.5, "end": 1.25, "speaker": "speaker_0"}]


def test_run_diarization_does_not_retry_on_400(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wav = tmp_path / "call.wav"
    wav.write_bytes(b"RIFFaudio")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")

    call_count = 0

    def _fake_post(url: str, **kwargs: Any) -> httpx.Response:
        nonlocal call_count
        _ = (url, kwargs)
        call_count += 1
        return _make_response(400, text="bad audio")

    monkeypatch.setattr(diarizer.httpx, "post", _fake_post)

    with pytest.raises(RuntimeError, match="400"):
        run_diarization(str(wav))
    assert call_count == 1
