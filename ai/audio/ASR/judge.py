import base64
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from ai.agents.models.audio_agents.audio_models import PROVIDERS
from ai.audio.schemas import (
    AlignedSegment,
    AlignedTranscript,
    CorrectionItem,
    JudgedSegment,
    JudgedTranscript,
    JudgeResult,
    PreparedAudio,
    SpeakerRole,
)

from .preprocessing import prepare_audio_for_gemini, validate_audio_file
from .transcription import PROJECT_ROOT, load_prompt

load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(PROJECT_ROOT / "backend" / ".env", override=False)

DEFAULT_REFERENCE_PATH = PROJECT_ROOT / "docs" / "Raqeeb Bank Critical STT Reference.txt"
DEFAULT_JUDGE_MODEL = PROVIDERS["gemini_judge"]["default_model"]
ALLOWED_ROLES: set[SpeakerRole] = {"agent", "customer", "unknown"}
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_S = 1.5


def load_stt_reference(reference_path: Path | None = None) -> str:
    """Load the banking domain critical STT spelling reference."""
    path = reference_path or DEFAULT_REFERENCE_PATH
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return json.loads(cleaned)


def _normalize_speaker_map(raw_map: Any) -> dict[str, SpeakerRole]:
    if not isinstance(raw_map, dict):
        return {}
    speaker_map: dict[str, SpeakerRole] = {}
    for key, val in raw_map.items():
        role = str(val).strip().lower()
        speaker_map[str(key).strip()] = role if role in ALLOWED_ROLES else "unknown"  # type: ignore[assignment]
    return speaker_map


def verify_aligned_transcript_with_judge(
    audio: PreparedAudio,
    aligned_segments: list[AlignedSegment],
    api_key: str,
    model: str = DEFAULT_JUDGE_MODEL,
    reference_text: str | None = None,
    prompt: str | None = None,
    timeout: float = 120.0,
    max_retries: int = DEFAULT_MAX_RETRIES,
    backoff_s: float = DEFAULT_BACKOFF_S,
) -> JudgeResult:
    """Verify diarized segments against original audio, map speakers, and fix STT errors.

    Preserves exact `start`/`end` timestamps from Alignment via strict 1-to-1 `id` mapping
    and applies `speaker_map` (`speaker_1`/`speaker_2` -> `agent`/`customer`) consistently
    across all segments in Python.
    """
    cfg = PROVIDERS["gemini_judge"]
    url = cfg["url"].format(model=model)
    system_instruction = prompt or load_prompt("alignment_judge_asr.md")
    reference = reference_text if reference_text is not None else load_stt_reference()

    numbered_segments = [
        {
            "id": i,
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "speaker": seg.speaker,
            "text": seg.text,
        }
        for i, seg in enumerate(aligned_segments)
    ]
    context_text = (
        f"ALIGNED_SEGMENTS:\n{json.dumps(numbered_segments, ensure_ascii=False)}\n\n"
        f"BANKING_CRITICAL_STT_REFERENCE:\n{reference}"
    )
    audio_b64 = base64.b64encode(audio.content).decode("utf-8")

    payload = {
        "systemInstruction": {
            "parts": [{"text": system_instruction}],
        },
        "contents": [
            {
                "parts": [
                    {"text": context_text},
                    {
                        "inlineData": {
                            "mimeType": audio.mime_type,
                            "data": audio_b64,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }

    start = time.time()
    response: httpx.Response | None = None
    last_error: str | None = None

    for attempt in range(max_retries + 1):
        try:
            response = httpx.post(url, params={"key": api_key}, json=payload, timeout=timeout)
        except httpx.TransportError as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < max_retries:
                time.sleep(backoff_s * (2**attempt))
                continue
            raise RuntimeError(f"ASR Judge transport error after retries: {last_error}") from exc

        if response.status_code == 200:
            break

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
            last_error = f"HTTP {response.status_code}: {response.text}"
            time.sleep(backoff_s * (2**attempt))
            continue

        raise RuntimeError(f"ASR Judge API Error ({response.status_code}): {response.text}")

    elapsed = time.time() - start

    if response is None or response.status_code != 200:
        raise RuntimeError(f"ASR Judge failed after retries: {last_error}")

    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"No candidates returned from ASR Judge: {data}")

    parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
    parsed = _extract_json_object(raw_text)

    speaker_map = _normalize_speaker_map(parsed.get("speaker_map"))
    text_by_id = {
        int(item["id"]): str(item.get("text", "")).strip()
        for item in (parsed.get("segments") or [])
        if isinstance(item, dict) and "id" in item and str(item.get("text", "")).strip()
    }

    # Deterministically keep exact alignment timestamps and apply speaker_map
    segments = [
        JudgedSegment(
            start=round(seg.start, 2),
            end=round(seg.end, 2),
            speaker=speaker_map.get(seg.speaker.strip(), "unknown"),
            text=text_by_id.get(i, seg.text),
        )
        for i, seg in enumerate(aligned_segments)
    ]

    corrections = [
        CorrectionItem(
            **{
                "from": str(item.get("from", "")),
                "to": str(item.get("to", "")),
                "reason": str(item.get("reason", "")),
            }
        )
        for item in (parsed.get("corrections") or [])
        if isinstance(item, dict)
        and item.get("from")
        and item.get("to")
        and str(item.get("from")).strip() != str(item.get("to")).strip()
    ]

    review_reasons = [str(r) for r in (parsed.get("review_reasons") or []) if str(r).strip()]

    return JudgeResult(
        speaker_map=speaker_map,
        segments=segments,
        corrections=corrections,
        needs_review=bool(parsed.get("needs_review", False)),
        review_reasons=review_reasons,
        model=model,
        elapsed_seconds=elapsed,
        raw_response=raw_text,
    )


def run_asr_judge(
    audio_path: str | Path,
    aligned_transcript: AlignedTranscript,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    gemini_api_key: str | None = None,
    timeout: float = 120.0,
) -> JudgedTranscript:
    """Step 3 (Judge): verify diarized segments against audio, map speakers, and fix STT errors."""
    path = validate_audio_file(audio_path)
    resolved_gemini_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_gemini_key:
        raise EnvironmentError("Missing GEMINI_API_KEY in environment or backend/.env.")

    try:
        gemini_audio = prepare_audio_for_gemini(path)
        judge_res = verify_aligned_transcript_with_judge(
            audio=gemini_audio,
            aligned_segments=aligned_transcript.segments,
            api_key=resolved_gemini_key,
            model=judge_model,
            timeout=timeout,
        )
        return JudgedTranscript(
            audio_id=aligned_transcript.audio_id,
            agent_id=aligned_transcript.agent_id,
            duration=aligned_transcript.duration,
            language=aligned_transcript.language,
            speaker_map=judge_res.speaker_map,
            segments=judge_res.segments,
            corrections=judge_res.corrections,
            needs_review=judge_res.needs_review,
            review_reasons=judge_res.review_reasons,
            judge_applied=True,
            timings={"judge_seconds": round(judge_res.elapsed_seconds, 3)},
        )
    except Exception as exc:
        fallback_segments = [
            JudgedSegment(
                start=round(seg.start, 2),
                end=round(seg.end, 2),
                speaker="unknown",
                text=seg.text,
            )
            for seg in aligned_transcript.segments
        ]
        return JudgedTranscript(
            audio_id=aligned_transcript.audio_id,
            agent_id=aligned_transcript.agent_id,
            duration=aligned_transcript.duration,
            language=aligned_transcript.language,
            speaker_map={},
            segments=fallback_segments,
            corrections=[],
            needs_review=True,
            review_reasons=[f"Judge verification failed: {exc}"],
            judge_applied=False,
            timings={},
        )
