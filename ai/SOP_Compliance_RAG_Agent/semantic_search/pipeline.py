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
    "guessed_within_category",
    "guessed",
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
    index: KBIndex,
    full_guesses: CategoryGuessResult,
    kb_key: str | None,
    category: str | None,
    subcategory: str | None,
    subcategory_id: int | str | None,
    taxonomy: TaxonomyStore,
    valid_kb_keys: set[str],
) -> tuple[str, CategorySource, bool, list[str]]:
    """Resolve kb_key using strict priority: kb_key -> subcat_id -> subcat -> ticket -> cat -> guess."""
    warnings: list[str] = list(call.warnings)
    needs_review = any("needs_review" in w for w in warnings)

    eff_cat = category if category is not None else call.provided_category
    cat_keys: list[str] = []
    if eff_cat is not None:
        cat_keys = kb_keys_for_category(eff_cat, taxonomy=taxonomy)
        if not cat_keys:
            warnings.append(f"الفئة المعطاة غير معروفة في التصنيف: {eff_cat!r}")
            needs_review = True

    resolved_key: str | None = None
    source: CategorySource | None = None

    # 1. Explicit kb_key
    if kb_key is not None:
        if kb_key in valid_kb_keys:
            resolved_key = kb_key
            source = "ticket_kb_key"
        else:
            warnings.append(f"مفتاح الفئة (kb_key) غير معروف: {kb_key!r}")
            needs_review = True

    # 2. Explicit subcategory_id
    if resolved_key is None and subcategory_id is not None:
        hit = resolve_subcategory(subcategory_id, taxonomy=taxonomy)
        if hit is not None:
            resolved_key = hit
            source = "ticket_subcategory"
        else:
            warnings.append(f"رقم الفئة الفرعية (subcategory_id) غير موجود: {subcategory_id!r}")
            needs_review = True

    # 3. Explicit subcategory name
    if resolved_key is None and subcategory is not None:
        hit = resolve_subcategory(subcategory, taxonomy=taxonomy)
        if hit is not None:
            resolved_key = hit
            source = "ticket_subcategory"
        else:
            warnings.append(f"اسم الفئة الفرعية (subcategory) غير معروف: {subcategory!r}")
            needs_review = True

    # 4. Fields from call JSON or sibling <stem>.ticket.json
    if resolved_key is None and call.provided_kb_key is not None:
        if call.provided_kb_key in valid_kb_keys:
            resolved_key = call.provided_kb_key
            source = "ticket_kb_key"
        else:
            warnings.append(f"مفتاح الفئة من التذكرة غير معروف: {call.provided_kb_key!r}")
            needs_review = True

    if resolved_key is None and call.provided_subcategory_id is not None:
        hit = resolve_subcategory(call.provided_subcategory_id, taxonomy=taxonomy)
        if hit is not None:
            resolved_key = hit
            source = "ticket_subcategory"
        else:
            warnings.append(
                f"رقم الفئة الفرعية من التذكرة غير موجود: {call.provided_subcategory_id!r}"
            )
            needs_review = True

    if resolved_key is None and call.provided_subcategory is not None:
        hit = resolve_subcategory(call.provided_subcategory, taxonomy=taxonomy)
        if hit is not None:
            resolved_key = hit
            source = "ticket_subcategory"
        else:
            warnings.append(
                f"اسم الفئة الفرعية من التذكرة غير معروف: {call.provided_subcategory!r}"
            )
            needs_review = True

    # Check category consistency if both resolved_key and category were provided
    if resolved_key is not None and cat_keys and resolved_key not in cat_keys:
        warnings.append(
            f"تعارض في التصنيف: {resolved_key} لا ينتمي إلى الفئة {eff_cat!r}؛ لم يتم تغييره تلقائياً."
        )
        needs_review = True

    # 5. Category only -> restricted guess
    if resolved_key is None and cat_keys:
        restricted = guess_category(call, index, k=3, allowed_kb_keys=set(cat_keys))
        if restricted.first_two_turns:
            resolved_key = restricted.first_two_turns[0].kb_key
        else:
            resolved_key = cat_keys[0]
        source = "guessed_within_category"
        needs_review = True

    # 6. Full guess
    if resolved_key is None:
        if full_guesses.first_two_turns:
            resolved_key = full_guesses.first_two_turns[0].kb_key
        else:
            resolved_key = sorted(valid_kb_keys)[0]
        source = "guessed"
        needs_review = True

    assert source is not None
    return resolved_key, source, needs_review, warnings


def prepare_agent_input(
    call_json: Path | str | dict[str, Any],
    kb_key: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    subcategory_id: int | str | None = None,
    *,
    call_obj: Call | None = None,
    index: KBIndex | None = None,
    config: RAGConfig | None = None,
    taxonomy: TaxonomyStore | None = None,
) -> AgentInput:
    """Run the full RAG + call-analysis pipeline and return AgentInput."""
    cfg = config or get_config()
    idx = index or KBIndex.load(cfg.index_dir, chunks_path=cfg.chunks_path)
    embedder = idx._get_embedder()
    tax = taxonomy or CSVTaxonomy(kb_path=cfg.kb_path)

    call = call_obj if call_obj is not None else load_call(call_json, kb_path=cfg.kb_path)
    full_guesses = guess_category(call, idx, k=3)
    top1_guess = full_guesses.first_two_turns[0].kb_key if full_guesses.first_two_turns else ""

    valid_kb_keys = set(list_kb_keys(cfg.kb_path))
    resolved_key, cat_source, needs_review, warnings = _resolve_category(
        call=call,
        index=idx,
        full_guesses=full_guesses,
        kb_key=kb_key,
        category=category,
        subcategory=subcategory,
        subcategory_id=subcategory_id,
        taxonomy=tax,
        valid_kb_keys=valid_kb_keys,
    )

    cat_check: str | None = None
    if cat_source in {"ticket_kb_key", "ticket_subcategory"} and top1_guess:
        cat_check = (
            "matches the ticket"
            if top1_guess == resolved_key
            else f"differs from the ticket ({resolved_key})"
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
        needs_review=needs_review,
        warnings=warnings,
        category_guesses=full_guesses,
        category_check=cat_check,
        checklist=checklist,
        checklist_prompt_text=prompt_text,
        evidence_candidates=evidences,
        fact_matches=facts,
    )
