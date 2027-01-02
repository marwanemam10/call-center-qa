from ..core.evidence import EvidenceStore
from ..schemas import Issue


def validate_category(ticket_subcategory_id: int, issues: list[Issue], store: EvidenceStore):
    """Returns (result, issues_for_output, review_reasons)."""
    output, proven = [], []
    for issue in issues:
        evidence = store.verify(issue.evidence)
        output.append({**issue.model_dump(exclude={"evidence"}),
                       "evidence_ids": [e.evidence_id for e in evidence]})
        if evidence:
            proven.append(issue)

    matches = [i for i in proven if i.subcategory_id == ticket_subcategory_id]
    matched = next((i for i in matches if i.role == "primary"), matches[0] if matches else None)
    reasons = []
    if matched:
        status = "consistent" if matched.role == "primary" else "partial"
        if status == "partial":
            reasons.append("Ticket category matches a secondary issue only.")
    elif any(i.role == "primary" and i.subcategory_id is not None for i in proven):
        status = "inconsistent"
    else:
        status = "needs_review"
        reasons.append("No issue with verified evidence could be classified.")
    result = {"status": status, "ticket_subcategory_id": ticket_subcategory_id,
              "predicted_subcategory_ids": [i.subcategory_id for i in proven],
              "matched_issue_id": matched.issue_id if matched else None}
    return result, output, reasons
