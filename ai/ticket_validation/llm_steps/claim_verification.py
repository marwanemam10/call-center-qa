from ..core.preprocessing import render
from ..schemas import ClaimList, KeyFact, Segment, Verification
from .base import QUOTES, STR, LLMClient, arr, enum, obj, run_step

SCHEMA = obj(
    results=arr(obj(claim_id=STR, evidence=QUOTES,
                    verdict=enum("supported", "contradicted", "insufficient", "out_of_call_scope"))),
    uncovered_fact_ids=arr(STR),
)


def verify_claims(client: LLMClient, segments: dict[str, Segment],
                  claims: ClaimList, facts: list[KeyFact]) -> Verification:
    payload = {
        "claims": [c.model_dump() for c in claims.claims],
        "key_facts": [{"fact_id": f.fact_id, "text": f.text} for f in facts],
        "transcript": render(segments),
    }
    return run_step(client, "claim_verification", payload, SCHEMA, Verification)
