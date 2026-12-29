"""DeepInfra API client for NVIDIA Nemotron-3-Diarization."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx

from ai.agents.models.audio_agents.audio_models import PROVIDERS

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 120.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_S = 1.0
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _load_env_file() -> None:
    """Load variables from repo root ``.env`` and ``backend/.env`` if available.

    Existing environment variables are never overwritten (``override=False``).
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        logger.debug("python-dotenv not installed; skipping automatic .env loading")
        return
    repo_root = Path(__file__).resolve().parents[3]
    load_dotenv(repo_root / ".env", override=False)
    load_dotenv(repo_root / "backend" / ".env", override=False)


def _validate_audio_file(audio_path: str) -> Path:
    """Validate that the audio file exists, is a regular file, and is non-empty."""
    path = Path(audio_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path.name}")
    if not path.is_file():
        raise ValueError(f"Audio path is not a regular file: {path.name}")
    if path.stat().st_size <= 0:
        raise ValueError(f"Audio file is empty: {path.name}")
    return path


def _log_inference_status(payload: Mapping[str, Any]) -> None:
    """Safely log DeepInfra inference runtime and cost metadata."""
    status = payload.get("inference_status")
    if not isinstance(status, Mapping):
        logger.info("DeepInfra inference_status missing from response")
        return

    runtime_ms = status.get("runtime_ms")
    cost = status.get("cost")
    logger.info(
        "DeepInfra diarization finished: runtime_ms=%s cost=%s",
        runtime_ms if runtime_ms is not None else "unknown",
        cost if cost is not None else "unknown",
    )


def _extract_turns(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Extract and sort speaker turns while preserving exact speaker labels."""
    raw_turns: list[Any] | None = None
    first_list_found = False
    for key in ("speaker_segments", "segments", "diarization", "output"):
        candidate = payload.get(key)
        if isinstance(candidate, list):
            if not first_list_found:
                raw_turns = candidate
                first_list_found = True
            if candidate:
                raw_turns = candidate
                break

    if raw_turns is None:
        raise ValueError(
            "Unexpected DeepInfra diarization response format; "
            f"available keys: {sorted(payload.keys())}"
        )

    turns: list[dict[str, Any]] = []
    for item in raw_turns:
        if not isinstance(item, Mapping):
            raise ValueError(f"Expected turn object in response, got {type(item).__name__}")
        for required_key in ("start", "end", "speaker"):
            if required_key not in item:
                raise ValueError(f"Missing required field '{required_key}' in diarization turn")
        turns.append(
            {
                "start": round(float(item["start"]), 2),
                "end": round(float(item["end"]), 2),
                "speaker": str(item["speaker"]),
            }
        )

    turns.sort(key=lambda t: (t["start"], t["end"], t["speaker"]))
    return turns


def run_diarization(
    audio_path: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_S,
    max_retries: int = DEFAULT_MAX_RETRIES,
    backoff_s: float = DEFAULT_BACKOFF_S,
) -> list[dict[str, Any]]:
    """Run speaker diarization on a preprocessed 16 kHz mono WAV via DeepInfra.

    Args:
        audio_path: Path to a non-empty WAV file.
        timeout: HTTP request timeout in seconds (default: 120.0).
        max_retries: Maximum number of retry attempts for 429/5xx responses.
        backoff_s: Initial exponential backoff delay in seconds.

    Returns:
        List of turn dicts (``{"start", "end", "speaker"}``) sorted ascending by ``start``,
        preserving the exact speaker labels returned by DeepInfra.

    Raises:
        FileNotFoundError: If ``audio_path`` does not exist.
        ValueError: If ``audio_path`` is empty/not a file or the API response is malformed.
        RuntimeError: If ``DEEPINFRA_API_KEY`` is missing or the API call fails.
    """
    resolved_path = _validate_audio_file(audio_path)

    _load_env_file()
    cfg = PROVIDERS["diarization"]
    env_key = cfg["env_key"]
    api_url = cfg["url"]

    api_key = os.environ.get(env_key, "").strip()
    if not api_key:
        raise RuntimeError(
            f"{env_key} environment variable is not set "
            "(export it or set it in a local .env file)"
        )

    audio_bytes = resolved_path.read_bytes()
    headers = {"Authorization": f"bearer {api_key}"}

    last_error: str | None = None
    response: httpx.Response | None = None

    for attempt in range(max_retries + 1):
        files = {"audio": (resolved_path.name, audio_bytes, "audio/wav")}
        try:
            response = httpx.post(
                api_url,
                headers=headers,
                files=files,
                timeout=timeout,
            )
        except httpx.TransportError as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < max_retries:
                delay = backoff_s * (2**attempt)
                logger.warning(
                    "DeepInfra diarization transport error (%s, attempt %d/%d); retrying in %.1fs",
                    type(exc).__name__,
                    attempt + 1,
                    max_retries + 1,
                    delay,
                )
                time.sleep(delay)
                continue
            raise RuntimeError(
                f"DeepInfra diarization failed after retries: {last_error}"
            ) from exc

        if response.status_code == 200:
            break

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
            delay = backoff_s * (2**attempt)
            last_error = f"HTTP {response.status_code}: {response.text}"
            logger.warning(
                "DeepInfra diarization returned %d (attempt %d/%d); retrying in %.1fs",
                response.status_code,
                attempt + 1,
                max_retries + 1,
                delay,
            )
            time.sleep(delay)
            continue

        raise RuntimeError(
            f"DeepInfra diarization API error ({response.status_code}): {response.text}"
        )

    if response is None or response.status_code != 200:
        raise RuntimeError(f"DeepInfra diarization failed after retries: {last_error}")

    payload = response.json()
    if not isinstance(payload, Mapping):
        raise ValueError(f"Expected JSON object from DeepInfra, got {type(payload).__name__}")

    _log_inference_status(payload)
    return _extract_turns(payload)
