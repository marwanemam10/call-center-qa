import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from ai.agents.models.audio_agents.audio_models import PROVIDERS
from ai.audio.schemas import ASROutput, CohereTranscriptionResult, PreparedAudio, WordTimestamp

from .preprocessing import prepare_audio_for_cohere, validate_audio_file

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROMPTS_DIR = PROJECT_ROOT / "ai" / "agents" / "prompts" / "audio_prompts"

load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(PROJECT_ROOT / "backend" / ".env", override=False)


def load_prompt(filename: str) -> str:
    """Load a prompt template from ai/agents/prompts/audio_prompts/."""
    prompt_path = PROMPTS_DIR / filename
    if not prompt_path.exists():
        raise FileNotFoundError(f"ASR prompt file not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8").strip()


def transcribe_with_cohere(
    audio: PreparedAudio,
    api_key: str,
    model: str | None = None,
    language: str = "ar",
    timeout: float = 120.0,
) -> CohereTranscriptionResult:
    """Transcribe audio and extract word-level timestamps in a single Cohere API call."""
    cfg = PROVIDERS["cohere"]
    chosen_model = model or cfg["default_model"]
    api_url = cfg["url"]
    headers = {"Authorization": f"Bearer {api_key}"}

    data: dict[str, str | list[str]] = {
        "model": chosen_model,
        "language": language,
        "response_format": "verbose_json",
        "timestamp_granularities[]": ["word"],
    }
    files = {"file": (audio.filename, audio.content, audio.mime_type)}

    start = time.time()
    response = httpx.post(api_url, headers=headers, data=data, files=files, timeout=timeout)
    elapsed = time.time() - start

    if response.status_code != 200:
        raise RuntimeError(f"Cohere API Error ({response.status_code}): {response.text}")

    payload = response.json()
    words = [
        WordTimestamp(
            word=str(item.get("word", item.get("text", ""))).strip(),
            start=round(float(item["start"]), 2),
            end=round(float(item["end"]), 2),
        )
        for item in (payload.get("words") or [])
        if "start" in item and "end" in item and str(item.get("word", item.get("text", ""))).strip()
    ]

    duration_raw = payload.get("duration")
    duration = float(duration_raw) if duration_raw is not None else None

    return CohereTranscriptionResult(
        text=str(payload.get("text", "")).strip(),
        language=payload.get("language"),
        duration=duration,
        words=words,
        model=chosen_model,
        elapsed_seconds=elapsed,
    )


def run_asr_transcription(
    audio_path: str | Path,
    audio_id: str | int,
    agent_id: str | int,
    language: str = "ar",
    cohere_model: str | None = None,
    cohere_api_key: str | None = None,
    timeout: float = 120.0,
) -> ASROutput:
    """Step 1 (ASR): transcribe audio with Cohere and return raw_text + word timestamps."""
    path = validate_audio_file(audio_path)
    resolved_cohere_key = cohere_api_key or os.getenv("COHERE_API_KEY")
    if not resolved_cohere_key:
        raise EnvironmentError("Missing COHERE_API_KEY in environment or backend/.env.")

    cohere_audio = prepare_audio_for_cohere(path)
    cohere_res = transcribe_with_cohere(
        audio=cohere_audio,
        api_key=resolved_cohere_key,
        model=cohere_model,
        language=language,
        timeout=timeout,
    )

    return ASROutput(
        audio_id=audio_id,
        agent_id=agent_id,
        duration=round(cohere_res.duration, 2) if cohere_res.duration is not None else None,
        language=cohere_res.language,
        raw_text=cohere_res.text,
        words=cohere_res.words,
    )
