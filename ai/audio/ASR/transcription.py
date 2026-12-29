import time
from pathlib import Path

import httpx

from ai.agents.models.audio_agents.asr_models import PROVIDERS

from .schemas import CohereTranscriptionResult, PreparedAudio, WordTimestamp

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROMPTS_DIR = PROJECT_ROOT / "ai" / "agents" / "prompts" / "audio_prompts"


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
