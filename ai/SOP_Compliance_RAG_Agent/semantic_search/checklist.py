"""Deterministic Arabic checklist builder from SOPBundle (no LLM)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import SOPBundle
from ai.SOP_Compliance_RAG_Agent.semantic_search.statuses import (
    AnswerType,
    allowed_statuses_for,
    compliant_status_for,
    render_status_definitions_ar,
)


class ChecklistItem(BaseModel):
    """Single deterministic checklist item derived from a verified KB item."""

    item_id: str
    group: Literal["global_step", "category_step", "fact", "forbidden", "override"]
    answer_type: AnswerType
    allowed_statuses: list[str]
    compliant_status: str
    fixed_status: str | None = None
    question_ar: str
    source_text_ar: str
    condition_ar: str | None = None
    severity: str | None = None
    mandatory: bool | None = None
    applies_when: str | None = None
    order: int | None = None
    order_matters: bool | None = None
    sub_items: list[str] = Field(default_factory=list)
    alternatives: list[str] = Field(default_factory=list)
    override_note: str | None = None
    exception_notes: list[str] = Field(default_factory=list)
    not_applicable_for_category: bool = False
    note_ar: str | None = None
    cross_category: str | None = None


def _format_step_question(text_ar: str) -> str:
    return f"هل قام الموظف بـ: {text_ar}؟"


def _format_sub_items(step: dict[str, Any], bank_ar: str) -> list[str]:
    out: list[str] = []
    for sub in step.get("sub_items", []):
        text = str(sub["text_ar"])
        if step.get("id") == "G-GREET" and sub.get("id") == "bank_name" and bank_ar:
            text = f"{text} ({bank_ar})"
        out.append(f"بند فرعي: {text}")
    return out


def _format_alternatives(step: dict[str, Any]) -> list[str]:
    return [f"بديل معتمد: {alt['text_ar']}" for alt in step.get("approved_alternatives", [])]


def build_checklist(bundle: SOPBundle) -> list[ChecklistItem]:
    """Build a deterministic ordered checklist from a verified SOPBundle."""
    overrides_by_step = {
        str(ov["global_step"]): str(ov["behavior"]) for ov in bundle.overrides
    }
    step_text_by_id = {
        str(s["id"]): str(s.get("text_ar") or s.get("ar") or "")
        for s in (bundle.global_steps + bundle.category_steps)
    }
    items: list[ChecklistItem] = []

    for step in bundle.global_steps:
        sid = str(step["id"])
        text_ar = str(step["text_ar"])
        applies_when = step.get("applies_when")
        mandatory = step.get("mandatory")
        not_applicable = False
        note_ar: str | None = None
        fixed_status: str | None = None

        if sid == "G-PHONE":
            mode = bundle.registered_phone_required
            if mode == "never":
                not_applicable = True
                note_ar = "لا ينطبق على هذه الفئة"
                fixed_status = "not_applicable"
                applies_when = None
            elif mode == "always":
                applies_when = None
                mandatory = True

        question_ar = "" if not_applicable else _format_step_question(text_ar)
        condition_ar = f"ينطبق فقط لو: {applies_when}" if applies_when else None

        items.append(
            ChecklistItem(
                item_id=sid,
                group="global_step",
                answer_type="step",
                allowed_statuses=allowed_statuses_for("step"),
                compliant_status=compliant_status_for("step"),
                fixed_status=fixed_status,
                question_ar=question_ar,
                source_text_ar=text_ar,
                condition_ar=condition_ar,
                severity=step.get("severity"),
                mandatory=mandatory,
                applies_when=applies_when,
                order=step.get("order"),
                order_matters=step.get("order_matters"),
                sub_items=_format_sub_items(step, bundle.bank_ar),
                alternatives=_format_alternatives(step),
                override_note=overrides_by_step.get(sid),
                not_applicable_for_category=not_applicable,
                note_ar=note_ar,
            )
        )

    for step in bundle.category_steps:
        sid = str(step["id"])
        text_ar = str(step["text_ar"])
        applies_when = step.get("applies_when")
        condition_ar = f"ينطبق فقط لو: {applies_when}" if applies_when else None
        items.append(
            ChecklistItem(
                item_id=sid,
                group="category_step",
                answer_type="step",
                allowed_statuses=allowed_statuses_for("step"),
                compliant_status=compliant_status_for("step"),
                question_ar=_format_step_question(text_ar),
                source_text_ar=text_ar,
                condition_ar=condition_ar,
                severity=step.get("severity"),
                mandatory=step.get("mandatory"),
                applies_when=applies_when,
                order=step.get("order"),
                order_matters=step.get("order_matters"),
                sub_items=_format_sub_items(step, bundle.bank_ar),
            )
        )

    for fact in bundle.facts:
        fid = str(fact["id"])
        ar = str(fact["ar"])
        items.append(
            ChecklistItem(
                item_id=fid,
                group="fact",
                answer_type="fact",
                allowed_statuses=allowed_statuses_for("fact"),
                compliant_status=compliant_status_for("fact"),
                question_ar=f"لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ {ar}",
                source_text_ar=ar,
            )
        )

    for pit in bundle.pitfalls:
        pid = str(pit["id"])
        text_ar = str(pit["text_ar"])
        exc_notes: list[str] = []
        for ref_id in pit.get("not_applicable_for", []):
            if ref_id in step_text_by_id:
                exc_notes.append(
                    f"استثناء: لا يُعتبر مخالفة في حالة: {step_text_by_id[ref_id]} ({ref_id})"
                )
        items.append(
            ChecklistItem(
                item_id=pid,
                group="forbidden",
                answer_type="forbidden",
                allowed_statuses=allowed_statuses_for("forbidden"),
                compliant_status=compliant_status_for("forbidden"),
                question_ar=f"هل حصل إن الموظف: {text_ar}؟ (الإجابة الصحيحة: لا)",
                source_text_ar=text_ar,
                severity=pit.get("severity"),
                exception_notes=exc_notes,
            )
        )

    return items


def render_checklist_for_prompt(
    checklist: list[ChecklistItem],
    bundle: SOPBundle | None = None,
) -> str:
    """Render build_checklist() output into the exact Arabic prompt text for Agent 1."""
    sections: list[str] = []
    if bundle is not None:
        sections.append(
            f"=== SOP Checklist: {bundle.name_ar} ({bundle.name_en}) | {bundle.kb_key} | KB {bundle.kb_version} ==="
        )
    sections.append(render_status_definitions_ar())

    group_headers = [
        ("global_step", "## الخطوات العامة (Global Steps)"),
        ("category_step", "## خطوات الفئة (Category Steps)"),
        ("fact", "## الحقائق والسياسات (Facts)"),
        ("forbidden", "## المحظورات والمخالفات (Forbidden)"),
    ]

    for grp, header in group_headers:
        grp_items = [c for c in checklist if c.group == grp]
        if not grp_items:
            continue
        lines = [header]
        for item in grp_items:
            sev_tag = f" [{item.severity}]" if item.severity else ""
            if item.not_applicable_for_category:
                lines.append(
                    f"- [{item.item_id}]{sev_tag} [{item.note_ar}] {item.source_text_ar} "
                    f"(fixed_status={item.fixed_status})"
                )
                continue
            lines.append(f"- [{item.item_id}]{sev_tag} {item.question_ar}")
            if item.condition_ar:
                lines.append(f"  * {item.condition_ar}")
            if item.order is not None:
                ord_str = f"الترتيب: {item.order}"
                if item.order_matters:
                    ord_str += " (الترتيب مهم)"
                lines.append(f"  * {ord_str}")
            for sub in item.sub_items:
                lines.append(f"  * {sub}")
            for alt in item.alternatives:
                lines.append(f"  * {alt}")
            if item.override_note:
                lines.append(f"  * استثناء: {item.override_note}")
            for exc in item.exception_notes:
                lines.append(f"  * {exc}")
            lines.append(f"  * الإجابات المسموحة: {', '.join(item.allowed_statuses)}")
            lines.append(f"  * الإجابة السليمة: {item.compliant_status}")
        sections.append("\n".join(lines))

    return "\n\n".join(sections)
