from ..schemas import ClaimList
from .base import STR, LLMClient, arr, obj, run_step

SCHEMA = obj(claims=arr(obj(claim_id=STR, text=STR)))


def extract_claims(client: LLMClient, description: str) -> ClaimList:
    """Blind step: never receives the transcript."""
    return run_step(client, "claim_extraction", {"description": description}, SCHEMA, ClaimList)
