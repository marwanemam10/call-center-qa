"""Deterministic Arabic checklist builder from SOPBundle (no LLM)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ai.rag.bundle import SOPBundle


class ChecklistItem(BaseModel):
    """Single deterministic checklist item derived from a verified KB item."""

    item_id: str
    group: Literal["global_step", "category_step", "fact", "forbidden", "override"]
    question_ar: str
    source_text_ar: str
    severity: str | None = None
    mandatory: bool | None = None
    applies_when: str | None = None
    order: int | None = None
    order_matters: bool | None = None
    sub_items: list[str] = Field(default_factory=list)
    override_note: str | None = None
    cross_category: str | None = None


def _format_step_question(text_ar: str, applies_when: str | None) -> str:
    prefix = f"(ينطبق فقط لو: {applies_when}) " if applies_when else ""
    return f"{prefix}هل قام الموظف بـ: {text_ar}؟"


def _format_sub_items(step: dict) -> list[str]:
    return [f"بند فرعي: {sub['text_ar']}" for sub in step.get("sub_items", [])]


def build_checklist(bundle: SOPBundle) -> list[ChecklistItem]:
    """Build a deterministic ordered checklist from a verified SOPBundle."""
    overrides_by_step = {
        str(ov["global_step"]): str(ov["behavior"]) for ov in bundle.overrides
    }
    items: list[ChecklistItem] = []

    for step in bundle.global_steps:
        sid = str(step["id"])
        text_ar = str(step["text_ar"])
        applies_when = step.get("applies_when")
        items.append(
            ChecklistItem(
                item_id=sid,
                group="global_step",
                question_ar=_format_step_question(text_ar, applies_when),
                source_text_ar=text_ar,
                severity=step.get("severity"),
                mandatory=step.get("mandatory"),
                applies_when=applies_when,
                order=step.get("order"),
                order_matters=step.get("order_matters"),
                sub_items=_format_sub_items(step),
                override_note=overrides_by_step.get(sid),
            )
        )

    for step in bundle.category_steps:
        sid = str(step["id"])
        text_ar = str(step["text_ar"])
        applies_when = step.get("applies_when")
        items.append(
            ChecklistItem(
                item_id=sid,
                group="category_step",
                question_ar=_format_step_question(text_ar, applies_when),
                source_text_ar=text_ar,
                severity=step.get("severity"),
                mandatory=step.get("mandatory"),
                applies_when=applies_when,
                order=step.get("order"),
                order_matters=step.get("order_matters"),
                sub_items=_format_sub_items(step),
            )
        )

    for fact in bundle.facts:
        fid = str(fact["id"])
        ar = str(fact["ar"])
        items.append(
            ChecklistItem(
                item_id=fid,
                group="fact",
                question_ar=f"لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ {ar}",
                source_text_ar=ar,
            )
        )

    for pit in bundle.pitfalls:
        pid = str(pit["id"])
        text_ar = str(pit["text_ar"])
        items.append(
            ChecklistItem(
                item_id=pid,
                group="forbidden",
                question_ar=f"هل وقع الموظف في: {text_ar}؟ (الإجابة الصحيحة: لا)",
                source_text_ar=text_ar,
                severity=pit.get("severity"),
            )
        )

    return items
