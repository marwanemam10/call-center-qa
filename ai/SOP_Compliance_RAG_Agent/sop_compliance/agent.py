"""Agent 1 (SOP Compliance Judge) runner with swappable LLM client and retry."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx
from dotenv import load_dotenv
from pydantic import ValidationError

from ai.agents.models.audio_agents.Providers import PROVIDERS
from ai.SOP_Compliance_RAG_Agent.sop_compliance.schemas import (
    PROMPT_VERSION,
    ComplianceResult,
    ItemComplianceResult,
    LLMComplianceOutput,
    map_checklist_group,
)
from ai.SOP_Compliance_RAG_Agent.sop_compliance.verify import check_completeness, verify_and_finalize
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput

_PROMPT_PATH = Path(__file__).resolve().parents[2] / "agents" / "prompts" / "sop_compliance_prompts" / f"system_{PROMPT_VERSION}.md"
_DEFAULT_LOG_DIR = Path(__file__).resolve().parent / "logs"

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


@runtime_checkable
class LLMClient(Protocol):
    """Swappable LLM client interface for Agent 1."""

    model_name: str

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.0,
    ) -> str:
        """Return raw JSON string from the LLM."""
        ...


class EnvLLMClient:
    """Default LLM client configured via environment variables (.env)."""

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        load_dotenv()
        self.provider = (provider or os.getenv("RAQEEB_LLM_PROVIDER", "gemini")).strip().lower()
        gemini_cfg = PROVIDERS["gemini_judge"]
        default_models = {
            "gemini": gemini_cfg["default_model"],
            "openai": "gpt-4o-mini",
            "deepinfra": "meta-llama/Meta-Llama-3.1-70B-Instruct",
        }
        self.model_name = (
            model or os.getenv("RAQEEB_LLM_MODEL") or default_models.get(self.provider, gemini_cfg["default_model"])
        ).strip()
        self.timeout_s = timeout_s

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.0,
    ) -> str:
        if self.provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt, temperature=temperature)
        if self.provider in ("openai", "deepinfra"):
            return self._call_openai_compat(system_prompt, user_prompt, temperature=temperature)
        raise ValueError(f"Unsupported RAQEEB_LLM_PROVIDER: {self.provider!r}")

    def _call_gemini(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        gemini_cfg = PROVIDERS["gemini_judge"]
        api_key = os.getenv(gemini_cfg["env_key"], "").strip()
        if not api_key:
            raise RuntimeError(f"{gemini_cfg['env_key']} is not set in environment/.env")
        url = gemini_cfg["url"].format(model=self.model_name)
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        resp = httpx.post(url, headers=headers, json=payload, timeout=self.timeout_s)
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def _call_openai_compat(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        if self.provider == "deepinfra":
            api_key = os.getenv("DEEPINFRA_API_KEY", "").strip()
            base_url = os.getenv("DEEPINFRA_BASE_URL", "https://api.deepinfra.com/v1/openai")
            if not api_key:
                raise RuntimeError("DEEPINFRA_API_KEY is not set in environment/.env")
        else:
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
            base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
            if not api_key:
                raise RuntimeError("OPENAI_API_KEY is not set in environment/.env")

        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        resp = httpx.post(url, headers=headers, json=payload, timeout=self.timeout_s)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _load_system_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _derive_call_id(agent_input: AgentInput) -> str:
    if agent_input.call.audio_path:
        return Path(agent_input.call.audio_path).stem
    turns_payload = json.dumps(
        [t.model_dump() for t in agent_input.call.turns],
        ensure_ascii=False,
        sort_keys=True,
    )
    digest = hashlib.sha256(turns_payload.encode("utf-8")).hexdigest()[:12]
    return f"call-{digest}"


def _build_user_prompt(agent_input: AgentInput) -> str:
    transcript_lines = [
        f"[turn {t.turn_index} | {t.role} | {t.start:.2f}s-{t.end:.2f}s] {t.text}"
        for t in agent_input.call.turns
    ]

    ev_hints = [
        {
            "item_id": ev.item_id,
            "group": ev.group,
            "note": "possibly relevant hints, not a verdict",
            "candidate_turns": [
                {"turn_index": m.turn_index, "text": m.text, "score": round(m.score, 4)}
                for m in ev.evidence_union
            ],
        }
        for ev in agent_input.evidence_candidates
    ]

    fact_hints = [
        {
            "turn_index": tf.turn_index,
            "note": "possibly relevant hints, not a verdict",
            "candidate_facts": [
                {
                    "item_id": fm.item_id,
                    "kb_key": fm.kb_key,
                    "cross_category": fm.cross_category,
                    "text": fm.text,
                    "score": round(fm.score, 4),
                }
                for fm in tf.matches
            ],
        }
        for tf in agent_input.fact_matches
        if tf.matches
    ]

    sections = [
        f"## Call Metadata\n- kb_key: {agent_input.kb_key}\n- kb_version: {agent_input.kb_version}\n- category_source: {agent_input.category_source}",
        "## Full Transcript\n" + "\n".join(transcript_lines),
        "## Exact SOP Checklist\n" + agent_input.checklist_prompt_text,
        "## Evidence Candidates (possibly relevant hints, not a verdict)\n"
        + json.dumps(ev_hints, ensure_ascii=False, indent=2),
        "## Fact Matches (possibly relevant hints, not a verdict)\n"
        + json.dumps(fact_hints, ensure_ascii=False, indent=2),
        "## Output Instructions\nReturn ONLY a valid JSON object with keys `items` (one entry per checklist item in exact checklist order) and `extra_facts`.",
    ]
    return "\n\n".join(sections)


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _parse_and_validate(
    raw_output: str,
    agent_input: AgentInput,
) -> tuple[LLMComplianceOutput | None, str | None]:
    cleaned = _strip_json_fences(raw_output)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON: {exc}"

    try:
        parsed = LLMComplianceOutput.model_validate(data)
    except ValidationError as exc:
        return None, f"Pydantic validation failed: {exc}"

    comp_errors = check_completeness(parsed.items, agent_input.checklist)
    if comp_errors:
        return None, "Completeness check failed: " + "; ".join(comp_errors)

    # Align item order and metadata deterministically with agent_input.checklist
    by_id = {item.item_id: item for item in parsed.items}
    ordered_items: list[ItemComplianceResult] = []
    for c_item in agent_input.checklist:
        item = by_id[c_item.item_id]
        item.group = map_checklist_group(c_item.group, c_item.answer_type)
        if item.severity is None:
            item.severity = c_item.severity
        ordered_items.append(item)
    parsed.items = ordered_items
    return parsed, None


def _build_fallback_result(
    agent_input: AgentInput,
    call_id: str,
    model_name: str,
    error_reason: str,
) -> ComplianceResult:
    items: list[ItemComplianceResult] = []
    for c_item in agent_input.checklist:
        grp = map_checklist_group(c_item.group, c_item.answer_type)
        if c_item.fixed_status == "not_applicable" and grp == "step":
            status = "not_applicable"
        elif grp == "fact":
            status = "not_mentioned"
        else:
            status = "cannot_evaluate"
        items.append(
            ItemComplianceResult(
                item_id=c_item.item_id,
                group=grp,
                severity=c_item.severity,
                status=status,  # type: ignore[arg-type]
                evidence=[],
                sub_items=[],
                reason_ar="تعذر إتمام التقييم بسبب فشل التحقق من مخرجات النموذج.",
                confidence=0.0,
            )
        )
    return ComplianceResult(
        call_id=call_id,
        kb_key=agent_input.kb_key,
        kb_version=agent_input.kb_version,
        model=model_name,
        prompt_version=PROMPT_VERSION,
        eval_status="cannot_evaluate",
        review_reasons=[error_reason],
        items=items,
        extra_facts=[],
        order_checks=[],
    )


def _log_run(
    log_dir: Path,
    *,
    inputs_hash: str,
    model: str,
    prompt_version: str,
    raw_llm_outputs: list[str],
    final_result: ComplianceResult,
) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "runs.jsonl"
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "inputs_hash": inputs_hash,
        "model": model,
        "prompt_version": prompt_version,
        "raw_llm_outputs": raw_llm_outputs,
        "final_result": final_result.model_dump(mode="json"),
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_agent1(
    agent_input: AgentInput,
    llm_client: LLMClient | None = None,
    *,
    kb_path: Path | None = None,
    log_dir: Path | None = None,
) -> ComplianceResult:
    """Run Agent 1 (SOP Compliance Judge) on an AgentInput and return verified ComplianceResult."""
    client: LLMClient = llm_client if llm_client is not None else EnvLLMClient()
    system_prompt = _load_system_prompt()
    user_prompt = _build_user_prompt(agent_input)
    call_id = _derive_call_id(agent_input)
    inputs_hash = hashlib.sha256(
        (system_prompt + "\n" + user_prompt).encode("utf-8")
    ).hexdigest()

    raw_outputs: list[str] = []
    parsed: LLMComplianceOutput | None = None
    last_error: str | None = None

    # Attempt 1
    raw_1 = client.generate_json(system_prompt, user_prompt, temperature=0.0)
    raw_outputs.append(raw_1)
    parsed, last_error = _parse_and_validate(raw_1, agent_input)

    # Retry once on invalid JSON, Pydantic validation error, or completeness failure
    if parsed is None and last_error is not None:
        retry_prompt = (
            f"{user_prompt}\n\n"
            f"## Previous Output Error (Fix and Return Valid JSON Only)\n{last_error}"
        )
        raw_2 = client.generate_json(system_prompt, retry_prompt, temperature=0.0)
        raw_outputs.append(raw_2)
        parsed, last_error = _parse_and_validate(raw_2, agent_input)

    if parsed is None:
        result = _build_fallback_result(
            agent_input,
            call_id,
            client.model_name,
            f"LLM output failed validation after retry: {last_error}",
        )
        result = verify_and_finalize(result, agent_input, kb_path=kb_path)
    else:
        result = ComplianceResult(
            call_id=call_id,
            kb_key=agent_input.kb_key,
            kb_version=agent_input.kb_version,
            model=client.model_name,
            prompt_version=PROMPT_VERSION,
            eval_status="evaluated",
            review_reasons=[],
            items=parsed.items,
            extra_facts=parsed.extra_facts,
            order_checks=[],
        )
        result = verify_and_finalize(result, agent_input, kb_path=kb_path)

    _log_run(
        log_dir or _DEFAULT_LOG_DIR,
        inputs_hash=inputs_hash,
        model=client.model_name,
        prompt_version=PROMPT_VERSION,
        raw_llm_outputs=raw_outputs,
        final_result=result,
    )
    return result
