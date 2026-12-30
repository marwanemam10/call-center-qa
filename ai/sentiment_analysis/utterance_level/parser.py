from pydantic import TypeAdapter, ValidationError

from ..schemas import LLMLabel

LABELS = TypeAdapter(list[LLMLabel])


class ParseError(ValueError):
    pass


def parse(raw: str, target_ids: list[int]) -> list[LLMLabel]:
    try:
        labels = LABELS.validate_json(raw)
    except ValidationError as error:
        raise ParseError("Invalid JSON or schema") from error
    ids = [label.segment_id for label in labels]
    if sorted(ids) != sorted(target_ids):
        raise ParseError(f"Expected segment ids {target_ids}, got {ids}")
    return sorted(labels, key=lambda label: label.segment_id)
