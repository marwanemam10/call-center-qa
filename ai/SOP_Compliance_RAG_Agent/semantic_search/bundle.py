"""Deterministic SOP bundle loader for Agent 1."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import load_kb

DEFAULT_KB_PATH = Path(__file__).resolve().parents[3] / "ai" / "kb" / "raqeeb_kb.yaml"


class UnknownCategoryError(KeyError):
    """Raised when a requested kb_key does not exist in the knowledge base."""


class SOPBundle(BaseModel):
    """Deterministic SOP bundle for a single ticket category."""

    kb_key: str
    kb_version: str
    bank_ar: str
    group: str
    name_ar: str
    name_en: str
    registered_phone_required: str
    verification_profile: str
    global_steps: list[dict[str, Any]]
    category_steps: list[dict[str, Any]]
    facts: list[dict[str, Any]]
    pitfalls: list[dict[str, Any]]
    overrides: list[dict[str, Any]]
    excluded_ids: list[str]


def list_kb_keys(kb_path: Path = DEFAULT_KB_PATH) -> list[str]:
    """Return all category kb_keys in deterministic YAML order."""
    kb = load_kb(kb_path)
    return [str(cat["category_id"]) for cat in kb.get("categories", [])]


def _sort_steps_by_order(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort steps with explicit integer `order` first, preserving YAML order on ties."""
    return sorted(
        steps,
        key=lambda s: (s.get("order") is None, s.get("order") if s.get("order") is not None else 0),
    )


def get_sop_bundle(kb_key: str, kb_path: Path = DEFAULT_KB_PATH) -> SOPBundle:
    """Build the deterministic SOPBundle for `kb_key` from `raqeeb_kb.yaml`.

    Raises UnknownCategoryError if `kb_key` is not in the KB.
    """
    kb = load_kb(kb_path)
    categories = {str(cat["category_id"]): cat for cat in kb.get("categories", [])}
    if kb_key not in categories:
        raise UnknownCategoryError(f"Unknown kb_key: {kb_key!r}")

    cat = categories[kb_key]
    excluded_ids: list[str] = []

    global_steps: list[dict[str, Any]] = []
    for step in kb.get("global_steps", []):
        if step.get("status") == "verified":
            global_steps.append(dict(step))
        else:
            excluded_ids.append(str(step["id"]))

    pitfalls: list[dict[str, Any]] = []
    for pit in kb.get("global_pitfalls", []):
        if pit.get("status") == "verified":
            pitfalls.append(dict(pit))
        else:
            excluded_ids.append(str(pit["id"]))

    category_steps_raw: list[dict[str, Any]] = []
    for step in cat.get("required_steps", []):
        if step.get("status") == "verified":
            category_steps_raw.append(dict(step))
        else:
            excluded_ids.append(str(step["id"]))
    category_steps = _sort_steps_by_order(category_steps_raw)

    facts: list[dict[str, Any]] = []
    for fact in cat.get("facts", []):
        if fact.get("status") == "verified":
            facts.append(dict(fact))
        else:
            excluded_ids.append(str(fact["id"]))

    for pit in cat.get("pitfalls", []):
        if pit.get("status") == "verified":
            pitfalls.append(dict(pit))
        else:
            excluded_ids.append(str(pit["id"]))

    overrides = [dict(ov) for ov in cat.get("overrides", [])]

    return SOPBundle(
        kb_key=kb_key,
        kb_version=str(kb["kb_version"]),
        bank_ar=str(kb.get("bank_ar", "")),
        group=str(cat["group"]),
        name_ar=str(cat["name_ar"]),
        name_en=str(cat["name_en"]),
        registered_phone_required=str(cat["registered_phone_required"]),
        verification_profile=str(cat["verification_profile"]),
        global_steps=global_steps,
        category_steps=category_steps,
        facts=facts,
        pitfalls=pitfalls,
        overrides=overrides,
        excluded_ids=excluded_ids,
    )
