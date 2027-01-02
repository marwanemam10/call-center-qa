from ..complaint_rules.loader import Rule, RuleSet
from ..core.evidence import EvidenceStore
from ..core.preprocessing import normalize
from ..schemas import ComplaintRequest, ConditionState, Segment

# Safety net only: a hit never sets the flag, it only asks for human review.
KEYWORDS = [normalize(w) for w in ("شكوى", "اشتكي", "أشتكي", "هشتكي", "complaint")]


def evaluate_rule(rule: Rule, states: dict, store: EvidenceStore):
    """Returns (matched | not_matched | undetermined, evidence)."""
    used, rejected = [], False

    def state_of(condition):
        nonlocal rejected
        found: ConditionState | None = states.get((rule.id, condition.id))
        if not found:
            return "unknown"
        if found.state != "met":
            return found.state
        evidence = store.verify(found.evidence)
        speaker = condition.evidence_from
        if not evidence or (speaker != "any" and speaker not in {e.speaker for e in evidence}):
            rejected = True
            return "unknown"
        used.extend(evidence)
        return "met"

    applies = [state_of(c) for c in rule.applies_when]
    if "not_met" in applies:
        return "not_matched", []
    if any(s != "met" for s in applies):
        return ("undetermined" if rejected else "not_matched"), []
    required = [state_of(c) for c in rule.requires]
    if "not_met" in required:
        return "not_matched", []
    return ("matched", used) if all(s == "met" for s in required) else ("undetermined", used)


def validate_complaint(ticket_value: bool, request: ComplaintRequest, conditions: list[ConditionState],
                       rules: RuleSet, segments: dict[str, Segment], store: EvidenceStore):
    states = {(c.rule_id, c.condition_id): c for c in conditions}
    triggers, undetermined, reasons = [], [], []

    if request.requested:
        evidence = store.verify(request.evidence)
        if any(e.speaker == "customer" for e in evidence):
            triggers.append({"type": "explicit_request", "rule_id": None,
                             "evidence_ids": [e.evidence_id for e in evidence]})
        else:
            reasons.append("A complaint request was reported without verified customer evidence.")

    for rule in rules.enabled():
        outcome, evidence = evaluate_rule(rule, states, store)
        if outcome == "matched":
            triggers.append({"type": "mandatory_rule", "rule_id": rule.id,
                             "evidence_ids": [e.evidence_id for e in evidence]})
        elif outcome == "undetermined":
            undetermined.append(rule.id)

    if not triggers:
        if undetermined:
            reasons.append("Mandatory rules could not be settled: " + ", ".join(undetermined))
        if not request.requested and any(
                s.speaker == "customer" and any(k in normalize(s.text) for k in KEYWORDS)
                for s in segments.values()):
            reasons.append("The customer mentioned a complaint but no request was detected.")

    detected = True if triggers else (None if reasons else False)
    if detected is None:
        status = "needs_review"
    elif detected == ticket_value:
        status = "consistent"
    elif ticket_value and not rules.mandatory_rules_complete:
        status = "needs_review"
        reasons.append("Mandatory rule list is incomplete.")
    else:
        status = "inconsistent"
    result = {"status": status, "ticket_value": ticket_value, "detected_value": detected,
              "triggers": triggers, "undetermined_rules": undetermined}
    return result, reasons if status == "needs_review" else []
