import base64
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

from ai.agents.models.audio_agents.asr_models import PROVIDERS

from .schemas import CorrectionItem, JudgeResult, PreparedAudio, TranscriptSegment, WordTimestamp
from .transcription import PROJECT_ROOT, load_prompt

DEFAULT_REFERENCE_PATH = PROJECT_ROOT / "docs" / "Raqeeb Bank Critical STT Reference.txt"
DEFAULT_JUDGE_MODEL = PROVIDERS["gemini_judge"]["default_model"]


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


def verify_transcript_with_judge(
    audio: PreparedAudio,
    aligned_segments: list[TranscriptSegment],
    word_timestamps: list[WordTimestamp],
    api_key: str,
    model: str = DEFAULT_JUDGE_MODEL,
    reference_text: str | None = None,
    prompt: str | None = None,
    timeout: float = 120.0,
) -> JudgeResult:
    """Verify Cohere transcript segments against original audio using Gemini Judge.

    Uses a strict 1-to-1 `id` mapping so original `start`/`end` timestamps and
    segment boundaries are preserved, while logging every correction made.
    """
    cfg = PROVIDERS["gemini_judge"]
    url = cfg["url"].format(model=model)
    system_instruction = prompt or load_prompt("alignment_judge_asr.md")
    reference = reference_text if reference_text is not None else load_stt_reference()

    numbered_segments = [
        {"id": i, "start": seg.start, "end": seg.end, "text": seg.text}
        for i, seg in enumerate(aligned_segments)
    ]
    words_payload = [w.model_dump() for w in word_timestamps]
    context_text = (
        f"ALIGNED_SEGMENTS:\n{json.dumps(numbered_segments, ensure_ascii=False)}\n\n"
        f"WORD_TIMESTAMPS:\n{json.dumps(words_payload, ensure_ascii=False)}\n\n"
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
    response = httpx.post(url, params={"key": api_key}, json=payload, timeout=timeout)
    elapsed = time.time() - start

    if response.status_code != 200:
        raise RuntimeError(f"ASR Judge API Error ({response.status_code}): {response.text}")

    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"No candidates returned from ASR Judge: {data}")

    parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
    parsed = _extract_json_object(raw_text)

    returned_items = parsed.get("segments") or parsed.get("transcript_segments") or []
    text_by_id = {
        int(item["id"]): str(item.get("text", "")).strip()
        for item in returned_items
        if "id" in item and str(item.get("text", "")).strip()
    }

    # Preserve exact original timestamps and segment count from Cohere
    segments = [
        TranscriptSegment(
            start=seg.start,
            end=seg.end,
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
        if isinstance(item, dict) and item.get("from") and item.get("to")
    ]

    review_reasons = [str(r) for r in (parsed.get("review_reasons") or []) if str(r).strip()]

    return JudgeResult(
        transcript_segments=segments,
        corrections=corrections,
        needs_review=bool(parsed.get("needs_review", False)),
        review_reasons=review_reasons,
        model=model,
        elapsed_seconds=elapsed,
        raw_response=raw_text,
    )
