"""Single entry point preparing the exact AgentInput payload for Agent 1."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from ai.rag.bundle import get_sop_bundle
from ai.rag.call_analysis import (
    Call,
    CategoryGuessResult,
    ChecklistEvidence,
    TurnFacts,
    guess_category,
    load_call,
    match_evidence,
    match_facts,
)
from ai.rag.checklist import ChecklistItem, build_checklist, render_checklist_for_prompt
from ai.rag.config import RAGConfig, get_config
from ai.rag.index import KBIndex


class AgentInput(BaseModel):
    """Exact structured input passed to Agent 1 (no evaluation fields)."""

    kb_version: str
    model: str
    backend: str
    window_size: int
    window_stride: int
    call: Call
    kb_key: str
    category_source: Literal["from_ticket", "guessed"]
    category_guesses: CategoryGuessResult
    category_check: str | None = None
    checklist: list[ChecklistItem]
    checklist_prompt_text: str
    evidence_candidates: list[ChecklistEvidence]
    fact_matches: list[TurnFacts]


def prepare_agent_input(
    call_json: Path | str | dict[str, Any],
    kb_key: str | None = None,
    *,
    call_obj: Call | None = None,
    index: KBIndex | None = None,
    config: RAGConfig | None = None,
) -> AgentInput:
    """Run the full RAG + call-analysis pipeline and return AgentInput."""
    cfg = config or get_config()
    idx = index or KBIndex.load(cfg.index_dir, chunks_path=cfg.chunks_path)
    embedder = idx._get_embedder()

    call = call_obj if call_obj is not None else load_call(call_json, kb_path=cfg.kb_path)
    guesses = guess_category(call, idx, k=3)
    top1_guess = guesses.first_two_turns[0].kb_key if guesses.first_two_turns else ""

    if kb_key is not None:
        resolved_key = kb_key
        cat_source: Literal["from_ticket", "guessed"] = (
            "from_ticket" if call.provided_kb_key == kb_key else "guessed"
        )
    elif call.provided_kb_key is not None:
        resolved_key = call.provided_kb_key
        cat_source = "from_ticket"
    else:
        resolved_key = top1_guess
        cat_source = "guessed"

    ticket_ref = call.provided_kb_key
    cat_check: str | None = None
    if ticket_ref and top1_guess:
        cat_check = (
            "matches the ticket"
            if top1_guess == ticket_ref
            else f"differs from the ticket ({ticket_ref})"
        )

    bundle = get_sop_bundle(resolved_key, cfg.kb_path)
    checklist = build_checklist(bundle)
    prompt_text = render_checklist_for_prompt(checklist, bundle=bundle)
    evidences = match_evidence(
        checklist,
        call,
        embedder,
        top_n=cfg.evidence_top_n,
        window=cfg.window_size,
        stride=cfg.window_stride,
    )
    facts = match_facts(
        call,
        idx,
        selected_kb_key=resolved_key,
        top_n=cfg.facts_top_n,
        window=cfg.window_size,
        stride=cfg.window_stride,
    )

    return AgentInput(
        kb_version=bundle.kb_version,
        model=str(idx.meta.get("model", cfg.embed_model)),
        backend=str(idx.meta.get("backend", cfg.embed_backend)),
        window_size=cfg.window_size,
        window_stride=cfg.window_stride,
        call=call,
        kb_key=resolved_key,
        category_source=cat_source,
        category_guesses=guesses,
        category_check=cat_check,
        checklist=checklist,
        checklist_prompt_text=prompt_text,
        evidence_candidates=evidences,
        fact_matches=facts,
    )
