from ..complaint_rules.loader import RuleSet
from ..core.preprocessing import render
from ..schemas import Segment, TaxonomyEntry, Understanding
from .base import QUOTES, STR, LLMClient, arr, enum, obj, run_step

SCHEMA = obj(
    issues=arr(obj(issue_id=STR, summary=STR,
                   subcategory_id={"type": "INTEGER", "nullable": True},
                   role=enum("primary", "secondary"), evidence=QUOTES)),
    complaint_request=obj(requested={"type": "BOOLEAN"}, evidence=QUOTES),
    rule_conditions=arr(obj(rule_id=STR, condition_id=STR,
                            state=enum("met", "not_met", "unknown"), evidence=QUOTES)),
    key_facts=arr(obj(fact_id=STR, text=STR, evidence=QUOTES)),
)


def understand(client: LLMClient, segments: dict[str, Segment],
               taxonomy: list[TaxonomyEntry], rules: RuleSet) -> Understanding:
    """Blind step: never receives the ticket."""
    payload = {
        "taxonomy": [t.model_dump() for t in taxonomy],
        "complaint_rules": [
            {"rule_id": r.id, "conditions": [
                {"condition_id": c.id, "text": c.text.strip()} for c in r.applies_when + r.requires]}
            for r in rules.enabled()],
        "transcript": render(segments),
    }
    return run_step(client, "understanding", payload, SCHEMA, Understanding)
