"""Offline tests: the LLM is replaced by scripted answers."""
import json

from ai.agents.models.common.llm_client import LLMError
from ai.ticket_validation import TaxonomyEntry, TicketInput, TranscriptInput, validate_ticket
from ai.ticket_validation.complaint_rules.loader import load_rules
from ai.ticket_validation.core.evidence import EvidenceStore
from ai.ticket_validation.core.preprocessing import assign_ids, normalize
from ai.ticket_validation.schemas import ConditionState, Quote, Segment
from ai.ticket_validation.validators.complaint import evaluate_rule

TRANSCRIPT = TranscriptInput.model_validate({"audio_id": 1, "needs_review": True, "segments": [
    {"start": 0, "end": 5, "speaker": "customer", "text": "الكارت ضاع، وعايزة أقدم شكوى."},
    {"start": 5, "end": 9, "speaker": "agent", "text": "الكارت اتوقف نهائياً والرسوم 250 جنيه."}]})
TAXONOMY = [TaxonomyEntry(subcategory_id=7, category="Cards", subcategory="Lost / Stolen Card")]


def q(segment_id, quote):
    return [{"segment_id": segment_id, "quote": quote}]


class Fake:
    model = "fake"

    def __init__(self, verdict="supported", evidence=None, uncovered=()):
        self.answers = [
            {"issues": [{"issue_id": "i1", "summary": "كارت ضايع", "subcategory_id": 7,
                         "role": "primary", "evidence": q("seg_001", "الكارت ضاع")}],
             "complaint_request": {"requested": True, "evidence": q("seg_001", "عايزة أقدم شكوى")},
             "rule_conditions": [],
             "key_facts": [{"fact_id": "f1", "text": "الرسوم 250", "evidence": q("seg_002", "250 جنيه")}]},
            {"claims": [{"claim_id": "c1", "text": "تم إيقاف الكارت"}]},
            {"results": [{"claim_id": "c1", "verdict": verdict,
                          "evidence": q("seg_002", "الكارت اتوقف") if evidence is None else evidence}],
             "uncovered_fact_ids": list(uncovered)},
        ]
        self.prompts = []

    def generate(self, system, user, schema):
        self.prompts.append(user)
        return json.dumps(self.answers[len(self.prompts) - 1], ensure_ascii=False)


def run(client, is_complaint=True, subcategory_id=7):
    ticket = TicketInput(ticket_id=1, subcategory_id=subcategory_id,
                         is_complaint=is_complaint, description="وصف-التذكرة")
    return validate_ticket(ticket, TRANSCRIPT, TAXONOMY, client=client)


def test_consistent_ticket_and_blind_steps():
    fake = Fake()
    result = run(fake)
    assert result.overall_status == "consistent"
    assert "وصف-التذكرة" not in fake.prompts[0] and "needs_review" not in fake.prompts[0]
    assert "transcript" not in fake.prompts[1]


def test_wrong_flag_and_category():
    assert run(Fake(), is_complaint=False).dimensions["complaint"]["status"] == "inconsistent"
    assert run(Fake(), subcategory_id=1).dimensions["category"]["status"] == "inconsistent"


def test_fabricated_contradiction_is_downgraded():
    result = run(Fake("contradicted", q("seg_002", "الكارت لسه شغال")))
    assert result.dimensions["description"]["claims"][0]["verdict"] == "insufficient"
    assert result.overall_status == "needs_review"


def test_missing_information_needs_review():
    assert run(Fake(uncovered=["f1"])).overall_status == "needs_review"


def test_llm_failure_is_never_consistent():
    class Broken:
        model = "broken"

        def generate(self, *args):
            raise LLMError("boom")

    result = run(Broken())
    assert result.processing_status == "failed" and result.overall_status is None


def test_quote_must_match_whole_words():
    store = EvidenceStore(assign_ids([Segment(start=0, end=1, text="عملية بـ 150 جنيه")]))
    assert not store.verify([Quote(segment_id="seg_001", quote="50 جنيه")])
    assert store.verify([Quote(segment_id="seg_001", quote="150 جنيه")])
    assert normalize("أإآ ة ى ١٥٠") == "ااا ه ي 150"


def test_rule_needs_the_right_speaker():
    rules = load_rules()
    assert len(rules.enabled()) == 6 and rules.mandatory_rules_complete
    rule = next(r for r in rules.rules if r.id == "loan_installment_paid_still_due")
    segments = assign_ids([Segment(start=0, end=1, speaker="customer", text="دفعت القسط ولسه مستحق")])

    def state(condition, value, evidence):
        return ConditionState(rule_id=rule.id, condition_id=condition, state=value, evidence=evidence)

    said = [Quote(segment_id="seg_001", quote="لسه مستحق")]
    states = {(rule.id, "paid_but_shows_due"): state("paid_but_shows_due", "met", said),
              (rule.id, "unsettled_after_check"): state("unsettled_after_check", "met", said)}
    assert evaluate_rule(rule, states, EvidenceStore(segments))[0] == "undetermined"
    assert evaluate_rule(rule, {}, EvidenceStore(segments))[0] == "not_matched"
