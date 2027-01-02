from ..core.evidence import EvidenceStore
from ..core.preprocessing import numbers
from ..schemas import ClaimList, KeyFact, Segment, Verification


def validate_description(claims: ClaimList, verification: Verification, facts: list[KeyFact],
                         segments: dict[str, Segment], store: EvidenceStore):
    checks = {c.claim_id: c for c in verification.results}
    rows, reasons = [], []
    for claim in claims.claims:
        check = checks.get(claim.claim_id)
        verdict = check.verdict if check else "insufficient"
        evidence = store.verify(check.evidence) if check else []
        if verdict in ("supported", "contradicted") and not evidence:
            verdict = "insufficient"
            reasons.append(f"{claim.claim_id}: verdict had no verifiable quote.")
        elif verdict == "supported":
            said = set().union(*(numbers(segments[e.segment_id].text) for e in evidence))
            if not numbers(claim.text) <= said:
                verdict = "insufficient"
                reasons.append(f"{claim.claim_id}: a number in the claim is not in the cited segments.")
        rows.append({"claim_id": claim.claim_id, "text": claim.text, "verdict": verdict,
                     "evidence_ids": [e.evidence_id for e in evidence]})

    missing = []
    for fact in facts:
        if fact.fact_id in verification.uncovered_fact_ids:
            evidence = store.verify(fact.evidence)
            if evidence:
                missing.append({"text": fact.text, "evidence_ids": [e.evidence_id for e in evidence]})

    verdicts = {r["verdict"] for r in rows}
    if "contradicted" in verdicts:
        status = "inconsistent"
    elif not rows or "insufficient" in verdicts or missing:
        status = "needs_review"
        if not rows:
            reasons.append("No claims were extracted from the description.")
        if "insufficient" in verdicts:
            reasons.append("Some claims are not confirmed by the call.")
        if missing:
            reasons.append("Important information is missing from the description.")
    else:
        status = "consistent"
    return {"status": status, "claims": rows, "missing_information": missing}, reasons
