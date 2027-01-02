def overall_status(dimensions: dict[str, dict]) -> str:
    statuses = {d["status"] for d in dimensions.values()}
    if "inconsistent" in statuses:
        return "inconsistent"
    if statuses & {"needs_review", "partial"}:
        return "needs_review"
    return "consistent"


def explain(status: str, dimensions: dict[str, dict]) -> str:
    """Deterministic summary, so it can never disagree with the JSON."""
    category, complaint, description = (dimensions[k] for k in ("category", "complaint", "description"))
    lines = [f"Ticket validation: {status}.",
             f"Category: {category['status']}.",
             f"Complaint: {complaint['status']} (ticket={complaint['ticket_value']}, "
             f"detected={complaint['detected_value']}).",
             f"Description: {description['status']}."]
    lines += [f"Contradicted: {c['text']}" for c in description["claims"] if c["verdict"] == "contradicted"]
    lines += [f"Not confirmed: {c['text']}" for c in description["claims"] if c["verdict"] == "insufficient"]
    lines += [f"Missing: {m['text']}" for m in description["missing_information"]]
    return "\n".join(lines)
