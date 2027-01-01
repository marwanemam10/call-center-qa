"""Input, LLM-step and output contracts. No backend or database imports."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["consistent", "partial", "inconsistent", "needs_review"]
Speaker = Literal["agent", "customer", "unknown"]
Verdict = Literal["supported", "contradicted", "insufficient", "out_of_call_scope"]
State = Literal["met", "not_met", "unknown"]


# ---------- input
class TicketInput(BaseModel):
    ticket_id: int
    subcategory_id: int
    is_complaint: bool
    description: str = Field(min_length=1)


class Segment(BaseModel):
    start: float
    end: float
    speaker: Speaker = "unknown"
    text: str


class TranscriptInput(BaseModel):
    """Accepts the audio pipeline JSON; every other key (needs_review, ...) is dropped."""
    model_config = ConfigDict(extra="ignore")
    audio_id: str | int
    language: str | None = None
    duration: float | None = None
    segments: list[Segment] = Field(min_length=1)


class TaxonomyEntry(BaseModel):
    subcategory_id: int
    category: str
    subcategory: str


# ---------- LLM step outputs
class Quote(BaseModel):
    segment_id: str
    quote: str


class Issue(BaseModel):
    issue_id: str
    summary: str
    subcategory_id: int | None = None
    role: Literal["primary", "secondary"]
    evidence: list[Quote] = []


class ComplaintRequest(BaseModel):
    requested: bool
    evidence: list[Quote] = []


class ConditionState(BaseModel):
    rule_id: str
    condition_id: str
    state: State
    evidence: list[Quote] = []


class KeyFact(BaseModel):
    fact_id: str
    text: str
    evidence: list[Quote] = []


class Understanding(BaseModel):
    issues: list[Issue]
    complaint_request: ComplaintRequest
    rule_conditions: list[ConditionState]
    key_facts: list[KeyFact]


class Claim(BaseModel):
    claim_id: str
    text: str


class ClaimList(BaseModel):
    claims: list[Claim]


class ClaimCheck(BaseModel):
    claim_id: str
    verdict: Verdict
    evidence: list[Quote] = []


class Verification(BaseModel):
    results: list[ClaimCheck]
    uncovered_fact_ids: list[str] = []


# ---------- output
class Evidence(BaseModel):
    evidence_id: str
    segment_id: str
    speaker: Speaker
    start: float
    end: float
    quote: str


class ValidationResult(BaseModel):
    schema_version: str = "1.0"
    audio_id: str | int
    ticket_id: int
    ticket_snapshot: TicketInput
    processing_status: Literal["completed", "failed"]
    error: str | None = None
    overall_status: Literal["consistent", "inconsistent", "needs_review"] | None = None
    explanation: str = ""
    issues: list[dict] = []
    dimensions: dict[str, dict] = {}
    evidence: list[Evidence] = []
    review_reasons: list[str] = []
    meta: dict = {}
