"""Single entry point preparing the exact AgentInput payload for Agent 1."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle, list_kb_keys
from ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis import (
    Call,
    CategoryGuessResult,
    ChecklistEvidence,
    TurnFacts,
    guess_category,
    load_call,
    match_evidence,
    match_facts,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import ChecklistItem, build_checklist, render_checklist_for_prompt
from ai.SOP_Compliance_RAG_Agent.semantic_search.config import RAGConfig, get_config
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import KBIndex
from ai.SOP_Compliance_RAG_Agent.semantic_search.taxonomy import (
    CSVTaxonomy,
    TaxonomyStore,
    kb_keys_for_category,
    resolve_subcategory,
)

CategorySource = Literal[
    "ticket_kb_key",
    "ticket_subcategory",
]


class AgentInput(BaseModel):
    """Exact structured input passed to Agent 1 (no evaluation fields)."""

    kb_version: str
    model: str
    backend: str
    window_size: int
    window_stride: int
    call: Call
    kb_key: str
    category_source: CategorySource
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    category_guesses: CategoryGuessResult
    category_check: str | None = None
    checklist: list[ChecklistItem]
    checklist_prompt_text: str
    evidence_candidates: list[ChecklistEvidence]
    fact_matches: list[TurnFacts]


def _resolve_category(
    *,
    call: Call,
    kb_key: str | None,
    category: int | str | None,
    subcategory: str | None,
    subcategory_id: int | str | None,
    taxonomy: TaxonomyStore,
    valid_kb_keys: set[str],
) -> tuple[str, CategorySource]:
    """Resolve kb_key using kb_key / subcategory_id / subcategory, rejecting conflicts.

    Both ``category`` (id or name) and at least one of ``kb_key`` / ``subcategory_id`` /
    ``subcategory`` must be provided (either as arguments or via the ticket metadata on ``call``).
    Raises ``ValueError`` if ticket data is missing, unknown, or inconsistent.
    """
    eff_cat = category if category is not None else call.provided_category
    if eff_cat is None or not str(eff_cat).strip():
        raise ValueError("Ticket category is required and cannot be empty.")

    cat_keys = kb_keys_for_category(eff_cat, taxonomy=taxonomy)
    if not cat_keys:
        raise ValueError(f"Unknown ticket category: {eff_cat!r}")

    eff_kb_key = kb_key if kb_key is not None else call.provided_kb_key
    eff_subcat_id = subcategory_id if subcategory_id is not None else call.provided_subcategory_id
    eff_subcat = subcategory if subcategory is not None else call.provided_subcategory

    if eff_kb_key is None and eff_subcat_id is None and eff_subcat is None:
        raise ValueError(
            "At least one of kb_key, subcategory_id, or subcategory is required together with category."
        )

    resolved_sources: list[tuple[str, Any, str]] = []

    if eff_kb_key is not None:
        if eff_kb_key not in valid_kb_keys:
            raise ValueError(f"Unknown kb_key: {eff_kb_key!r}")
        resolved_sources.append(("kb_key", eff_kb_key, eff_kb_key))

    if eff_subcat_id is not None:
        hit = resolve_subcategory(eff_subcat_id, taxonomy=taxonomy)
        if hit is None:
            raise ValueError(f"Unknown subcategory_id: {eff_subcat_id!r}")
        resolved_sources.append(("subcategory_id", eff_subcat_id, hit))

    if eff_subcat is not None:
        hit = resolve_subcategory(eff_subcat, taxonomy=taxonomy)
        if hit is None:
            raise ValueError(f"Unknown subcategory: {eff_subcat!r}")
        resolved_sources.append(("subcategory", eff_subcat, hit))

    distinct_keys = {k for _, _, k in resolved_sources}
    if len(distinct_keys) > 1:
        details = ", ".join(f"{name}={val!r} (-> {key})" for name, val, key in resolved_sources)
        raise ValueError(f"Conflicting ticket fields: {details}")

    resolved_key = resolved_sources[0][2]
    source: CategorySource = "ticket_kb_key" if eff_kb_key is not None else "ticket_subcategory"

    if resolved_key not in cat_keys:
        raise ValueError(
            f"Subcategory/kb_key {resolved_key!r} does not belong to category {eff_cat!r}."
        )

    return resolved_key, source


def prepare_agent_input(
    call_json: Path | str | dict[str, Any],
    *,
    category: int | str | None = None,
    subcategory: str | None = None,
    subcategory_id: int | str | None = None,
    kb_key: str | None = None,
    call_obj: Call | None = None,
    index: KBIndex | None = None,
    config: RAGConfig | None = None,
    taxonomy: TaxonomyStore | None = None,
) -> AgentInput:
    """Run the full RAG + call-analysis pipeline and return AgentInput."""
    cfg = config or get_config()
    tax = taxonomy or CSVTaxonomy(kb_path=cfg.kb_path)
    call = call_obj if call_obj is not None else load_call(call_json, kb_path=cfg.kb_path)

    valid_kb_keys = set(list_kb_keys(cfg.kb_path))
    resolved_key, cat_source = _resolve_category(
        call=call,
        kb_key=kb_key,
        category=category,
        subcategory=subcategory,
        subcategory_id=subcategory_id,
        taxonomy=tax,
        valid_kb_keys=valid_kb_keys,
    )

    idx = index or KBIndex.load(cfg.index_dir, chunks_path=cfg.chunks_path)
    embedder = idx._get_embedder()

    search_k = max(3, cfg.conflict_top_k)
    full_guesses = guess_category(call, idx, k=search_k)
    all_turns_keys = [g.kb_key for g in full_guesses.all_turns[: cfg.conflict_top_k]]

    warnings: list[str] = list(call.warnings)
    review_reasons: list[str] = []
    if call.asr_needs_review:
        review_reasons.append("Upstream ASR flagged needs_review=True")
    if call.unknown_speaker_ratio > 0.20:
        review_reasons.append(
            f"نسبة كلام المتحدث غير المعروف ({call.unknown_speaker_ratio:.0%}) تتجاوز 20%."
        )
    if not any(t.role == "employee" for t in call.turns):
        review_reasons.append("no employee turns identified")

    cat_check: str | None = None
    if all_turns_keys:
        if resolved_key == all_turns_keys[0]:
            cat_check = "matches the ticket (top-1)"
        elif resolved_key in all_turns_keys:
            cat_check = f"matches the ticket (within top-{cfg.conflict_top_k})"
        else:
            cat_check = f"differs from the ticket ({resolved_key})"
            conflict_msg = (
                f"تصنيف المكالمة ({all_turns_keys[0]}) يختلف عن تصنيف التذكرة ({resolved_key}) خارج أول {cfg.conflict_top_k} فئات."
            )
            review_reasons.append(conflict_msg)
            warnings.append(conflict_msg)

    needs_review = bool(review_reasons)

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
        needs_review=needs_review,
        review_reasons=review_reasons,
        warnings=warnings,
        category_guesses=full_guesses,
        category_check=cat_check,
        checklist=checklist,
        checklist_prompt_text=prompt_text,
        evidence_candidates=evidences,
        fact_matches=facts,
    )
