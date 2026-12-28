"""Deterministic SOP bundle loader and prompt renderer for Agent 1."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ai.rag.chunker import SEVERITY_AR, load_kb

DEFAULT_KB_PATH = Path("ai/kb/raqeeb_kb.yaml")

PHONE_MODE_AR: dict[str, str] = {
    "never": "غير مطلوب",
    "when_action": "مطلوب عند تنفيذ إجراء فعلي",
    "always": "مطلوب دائماً",
}

VERIFICATION_PROFILE_AR: dict[str, str] = {
    "standard": "قياسي (التحقق قبل أي إفصاح أو إجراء)",
    "lost_card_override": "استثناء كارت مسروق/مفقود (قفل الكارت أولاً ثم التحقق)",
}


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


def _format_item_extras(item: dict[str, Any]) -> list[str]:
    """Format all grading/routing metadata fields present on a KB item."""
    extras: list[str] = []

    if "mandatory" in item and item["mandatory"] is not None:
        extras.append("إلزامي" if item["mandatory"] else "شرطي/اختياري")
    if item.get("applies_when"):
        extras.append(f"شرط التطبيق: {item['applies_when']}")
    if "order" in item and item["order"] is not None:
        extras.append(f"الترتيب: {item['order']}")
    if "order_matters" in item and item["order_matters"] is not None:
        extras.append(f"الترتيب مهم: {'نعم' if item['order_matters'] else 'لا'}")
    if item.get("any_order"):
        extras.append("أي ترتيب مقبول")
    if item.get("must_precede"):
        extras.append(f"يجب أن يسبق: {item['must_precede']}")
    if item.get("position"):
        extras.append(f"الموضع: {item['position']}")
    if item.get("evidence_source"):
        extras.append(f"مصدر الدليل: {item['evidence_source']}")
    if item.get("product"):
        extras.append(f"المنتج: {item['product']}")
    if item.get("not_applicable_for"):
        extras.append(f"لا ينطبق على: {', '.join(item['not_applicable_for'])}")
    if item.get("sub_items"):
        subs = "، ".join(f"{s['id']}: {s['text_ar']}" for s in item["sub_items"])
        extras.append(f"بنود فرعية: {subs}")
    if item.get("approved_alternatives"):
        alts = "، ".join(f"{a['id']}: {a['text_ar']}" for a in item["approved_alternatives"])
        extras.append(f"البدائل المعتمدة: {alts}")
    if item.get("values"):
        extras.append(f"قيم مرجعية: {json.dumps(item['values'], ensure_ascii=False, sort_keys=True)}")
    if item.get("detect"):
        extras.append(f"تلميح الكشف: {item['detect']}")

    return extras


def _format_item_line(item: dict[str, Any]) -> str:
    """Format a single step, fact, or pitfall for the LLM prompt."""
    item_id = item["id"]
    sev = item.get("severity")
    sev_tag = f" [{SEVERITY_AR[sev]}]" if sev in SEVERITY_AR else ""
    text = item.get("text_ar") or item.get("ar") or ""
    lines = [f"- [{item_id}]{sev_tag} {text}"]
    for extra in _format_item_extras(item):
        lines.append(f"  * {extra}")
    return "\n".join(lines)


def render_for_prompt(bundle: SOPBundle) -> str:
    """DEPRECATED: use `ai.rag.checklist.render_checklist_for_prompt(build_checklist(bundle))` instead."""
    phone_ar = PHONE_MODE_AR.get(bundle.registered_phone_required, bundle.registered_phone_required)
    verif_ar = VERIFICATION_PROFILE_AR.get(bundle.verification_profile, bundle.verification_profile)

    sections: list[str] = [
        "\n".join(
            [
                f"=== SOP: {bundle.name_ar} ({bundle.name_en}) | {bundle.kb_key} ===",
                f"المجموعة: {bundle.group} | إصدار KB: {bundle.kb_version}",
                f"الرقم المسجل: {phone_ar} | نمط التحقق: {verif_ar}",
            ]
        )
    ]

    if bundle.overrides:
        global_by_id = {s["id"]: s for s in bundle.global_steps}
        ov_lines = ["## استثناءات خاصة بالفئة (Overrides)"]
        for ov in bundle.overrides:
            gid = ov["global_step"]
            g_step = global_by_id.get(gid)
            g_name = g_step["text_ar"] if g_step else gid
            ov_lines.append(f"- [OVERRIDE::{gid}] استثناء على ({gid} — {g_name}): {ov['behavior']}")
        sections.append("\n".join(ov_lines))

    if bundle.global_steps:
        lines = ["## الخطوات العامة (Global Steps)"]
        lines.extend(_format_item_line(s) for s in bundle.global_steps)
        sections.append("\n".join(lines))

    if bundle.category_steps:
        lines = ["## خطوات الفئة المطلوبة (Category Steps)"]
        lines.extend(_format_item_line(s) for s in bundle.category_steps)
        sections.append("\n".join(lines))

    if bundle.facts:
        lines = ["## الحقائق والسياسات المعتمدة (Facts)"]
        lines.extend(_format_item_line(f) for f in bundle.facts)
        sections.append("\n".join(lines))

    if bundle.pitfalls:
        lines = ["## المحظورات والمخالفات (Pitfalls)"]
        lines.extend(_format_item_line(p) for p in bundle.pitfalls)
        sections.append("\n".join(lines))

    return "\n\n".join(sections)
