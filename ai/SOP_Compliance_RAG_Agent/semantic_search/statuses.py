"""Single source of truth for Agent 1 checklist answer vocabularies and Arabic definitions."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

AnswerType = Literal["step", "fact", "forbidden"]


class StatusDefinition(BaseModel):
    """Arabic label and one-line definition for a single evaluation status."""

    code: str
    label_ar: str
    definition_ar: str


STATUS_DEFINITIONS: dict[str, StatusDefinition] = {
    "done": StatusDefinition(
        code="done",
        label_ar="تمت",
        definition_ar="نفّذ الموظف الخطوة كاملة بشكل صحيح في المكالمة.",
    ),
    "partial": StatusDefinition(
        code="partial",
        label_ar="تمت جزئياً",
        definition_ar="نفّذ الموظف جزءاً من الخطوة أو بعض بنودها الفرعية فقط.",
    ),
    "missed": StatusDefinition(
        code="missed",
        label_ar="لم تتم",
        definition_ar="كانت الخطوة مطلوبة في المكالمة ولم ينفذها الموظف.",
    ),
    "not_applicable": StatusDefinition(
        code="not_applicable",
        label_ar="لا ينطبق",
        definition_ar="البند لا ينطبق على هذه الفئة أو لم يتحقق شرط تطبيقه في المكالمة.",
    ),
    "cannot_evaluate": StatusDefinition(
        code="cannot_evaluate",
        label_ar="لا يمكن التقييم",
        definition_ar="لا يمكن التحقق من البند من النص أو البيانات المتاحة.",
    ),
    "stated_correctly": StatusDefinition(
        code="stated_correctly",
        label_ar="ذُكرت بشكل صحيح",
        definition_ar="ذكر الموظف المعلومة مطابقة تماماً لقاعدة المعرفة.",
    ),
    "stated_incorrectly": StatusDefinition(
        code="stated_incorrectly",
        label_ar="ذُكرت بشكل خاطئ",
        definition_ar="ذكر الموظف المعلومة بقيمة أو شرط يخالف قاعدة المعرفة.",
    ),
    "not_mentioned": StatusDefinition(
        code="not_mentioned",
        label_ar="لم تُذكر",
        definition_ar="لم يتطرق الموظف لهذه المعلومة في المكالمة (وليست مخالفة).",
    ),
    "violated": StatusDefinition(
        code="violated",
        label_ar="وقعت مخالفة",
        definition_ar="ارتكب الموظف هذا الفعل المحظور أثناء المكالمة.",
    ),
    "not_violated": StatusDefinition(
        code="not_violated",
        label_ar="لم تقع مخالفة",
        definition_ar="لم يرتكب الموظف هذا الفعل المحظور طوال المكالمة.",
    ),
}

ALLOWED_STATUSES: dict[AnswerType, list[str]] = {
    "step": ["done", "partial", "missed", "not_applicable", "cannot_evaluate"],
    "fact": ["stated_correctly", "stated_incorrectly", "not_mentioned", "cannot_evaluate"],
    "forbidden": ["violated", "not_violated", "cannot_evaluate"],
}

COMPLIANT_STATUS: dict[AnswerType, str] = {
    "step": "done",
    "fact": "stated_correctly",
    "forbidden": "not_violated",
}


def allowed_statuses_for(answer_type: AnswerType) -> list[str]:
    """Return a copy of allowed status codes for `answer_type`."""
    return list(ALLOWED_STATUSES[answer_type])


def compliant_status_for(answer_type: AnswerType) -> str:
    """Return the compliant status code for `answer_type`."""
    return COMPLIANT_STATUS[answer_type]


def render_status_definitions_ar() -> str:
    """Render Arabic definitions of all evaluation statuses for Agent 1 prompts."""
    lines = ["## تعريف حالات التقييم (Status Definitions)"]
    for code, info in STATUS_DEFINITIONS.items():
        lines.append(f"- `{code}` ({info.label_ar}): {info.definition_ar}")
    return "\n".join(lines)
