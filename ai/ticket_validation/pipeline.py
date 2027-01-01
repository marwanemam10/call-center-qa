from pydantic import ValidationError

from ai.agents.models.common.llm_client import GeminiClient, LLMError
from ai.agents.models.ticket_validation_agents.ticket_models import PROVIDERS

from .core.aggregation import explain, overall_status
from .complaint_rules.loader import RuleSet, load_rules
from .core.evidence import EvidenceStore
from .llm_steps.base import LLMClient
from .llm_steps.claim_extraction import extract_claims
from .llm_steps.claim_verification import verify_claims
from .llm_steps.understanding import understand
from .core.preprocessing import assign_ids
from .schemas import TaxonomyEntry, TicketInput, TranscriptInput, ValidationResult
from .validators.category import validate_category
from .validators.complaint import validate_complaint
from .validators.description import validate_description

PROMPT_VERSION = "1.0"


def default_client() -> GeminiClient:
    return GeminiClient(PROVIDERS["gemini_ticket_validation"])


def validate_ticket(ticket: TicketInput, transcript: TranscriptInput, taxonomy: list[TaxonomyEntry],
                    client: LLMClient | None = None, rules: RuleSet | None = None) -> ValidationResult:
    """Public entry point. A technical failure is never reported as 'consistent'."""
    base = {"audio_id": transcript.audio_id, "ticket_id": ticket.ticket_id, "ticket_snapshot": ticket}
    try:
        rules = rules or load_rules()
        client = client or default_client()
        segments = assign_ids(transcript.segments)
        store = EvidenceStore(segments)

        understanding = understand(client, segments, taxonomy, rules)
        claims = extract_claims(client, ticket.description)
        verification = verify_claims(client, segments, claims, understanding.key_facts)

        category, issues, r1 = validate_category(ticket.subcategory_id, understanding.issues, store)
        complaint, r2 = validate_complaint(ticket.is_complaint, understanding.complaint_request,
                                           understanding.rule_conditions, rules, segments, store)
        description, r3 = validate_description(claims, verification, understanding.key_facts,
                                               segments, store)
    except (LLMError, ValidationError, OSError) as error:
        return ValidationResult(**base, processing_status="failed", error=f"{type(error).__name__}: {error}")

    dimensions = {"category": category, "complaint": complaint, "description": description}
    status = overall_status(dimensions)
    return ValidationResult(
        **base, processing_status="completed", overall_status=status,
        explanation=explain(status, dimensions), issues=issues, dimensions=dimensions,
        evidence=store.items, review_reasons=r1 + r2 + r3,
        meta={"model": client.model, "prompt_version": PROMPT_VERSION, "rules_version": rules.version,
              "mandatory_rules_complete": rules.mandatory_rules_complete,
              "rejected_quotes": store.rejected})
