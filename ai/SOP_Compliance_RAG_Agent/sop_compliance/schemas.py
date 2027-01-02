"""Pydantic output models for Agent 1 (SOP Compliance Judge)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ai.SOP_Compliance_RAG_Agent.semantic_search.statuses import ALLOWED_STATUSES

EvalStatus = Literal["evaluated", "needs_review", "cannot_evaluate"]
ItemGroup = Literal["step", "fact", "forbidden"]
StepStatus = Literal["done", "partial", "missed", "not_applicable", "cannot_evaluate"]
FactStatus = Literal["stated_correctly", "stated_incorrectly", "not_mentioned", "cannot_evaluate"]
ForbiddenStatus = Literal["violated", "not_violated", "cannot_evaluate"]
ItemStatus = StepStatus | FactStatus | ForbiddenStatus
SpeakerRole = Literal["employee", "customer"]

PROMPT_VERSION = "v1"

ALLOWED_GROUP_STATUSES: dict[ItemGroup, set[str]] = {
    group: set(statuses) for group, statuses in ALLOWED_STATUSES.items()  # type: ignore[misc]
}


def map_checklist_group(raw_group: str, answer_type: str | None = None) -> ItemGroup:
    """Map a RAG ChecklistItem group/answer_type to Agent 1's ItemGroup."""
    if raw_group in ("global_step", "category_step", "override", "step"):
        return "step"
    if raw_group == "fact":
        return "fact"
    if raw_group == "forbidden":
        return "forbidden"
    if answer_type in ("step", "fact", "forbidden"):
        return answer_type  # type: ignore[return-value]
    return "step"


class EvidenceQuote(BaseModel):
    """Exact quote from a call turn supporting an evaluation decision."""

    turn_index: int = Field(ge=0)
    speaker_role: SpeakerRole
    quote: str = Field(min_length=1)


class SubItemResult(BaseModel):
    """Evaluation result for a single sub-item of a checklist step."""

    label: str
    status: StepStatus
    evidence: list[EvidenceQuote] = Field(default_factory=list)


class ItemComplianceResult(BaseModel):
    """Compliance judgment for a single checklist item."""

    item_id: str
    group: ItemGroup
    severity: str | None = None
    status: ItemStatus
    evidence: list[EvidenceQuote] = Field(default_factory=list)
    sub_items: list[SubItemResult] = Field(default_factory=list)
    stated_value: str | None = None
    kb_value: str | None = None
    reason_ar: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_status_for_group(self) -> "ItemComplianceResult":
        allowed = ALLOWED_GROUP_STATUSES[self.group]
        if self.status not in allowed:
            raise ValueError(
                f"Status {self.status!r} is not allowed for group {self.group!r}; "
                f"expected one of {sorted(allowed)}"
            )
        return self


class ExtraFactResult(BaseModel):
    """Cross-category KB fact mentioned by the employee during the call."""

    item_id: str
    kb_key: str
    status: FactStatus
    evidence: list[EvidenceQuote] = Field(default_factory=list)
    stated_value: str | None = None
    kb_value: str | None = None
    reason_ar: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class OrderCheckResult(BaseModel):
    """Deterministic chronological order check between two checklist items."""

    rule_id: str
    description_ar: str
    passed: bool | None = None
    first_item_id: str
    first_turn_index: int | None = None
    second_item_id: str
    second_turn_index: int | None = None
    reason_ar: str


class LLMComplianceOutput(BaseModel):
    """Raw structured JSON payload expected from the LLM."""

    items: list[ItemComplianceResult]
    extra_facts: list[ExtraFactResult] = Field(default_factory=list)


class ComplianceResult(BaseModel):
    """Final verified Agent 1 SOP Compliance output contract."""

    call_id: str
    employee_id: str | None = None
    kb_key: str
    kb_version: str
    model: str
    prompt_version: str = PROMPT_VERSION
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    eval_status: EvalStatus = "evaluated"
    review_reasons: list[str] = Field(default_factory=list)
    items: list[ItemComplianceResult] = Field(default_factory=list)
    extra_facts: list[ExtraFactResult] = Field(default_factory=list)
    order_checks: list[OrderCheckResult] = Field(default_factory=list)
