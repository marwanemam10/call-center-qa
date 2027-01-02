import json
from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

PROMPTS = Path(__file__).resolve().parents[2] / "agents" / "prompts" / "ticket_validation_prompts"
T = TypeVar("T", bound=BaseModel)


class LLMClient(Protocol):
    model: str

    def generate(self, system: str, user: str, schema: dict) -> str: ...


def obj(**properties) -> dict:
    required = [k for k, v in properties.items() if not v.get("nullable")]
    return {"type": "OBJECT", "properties": properties, "required": required}


def arr(items: dict) -> dict:
    return {"type": "ARRAY", "items": items}


def enum(*values: str) -> dict:
    return {"type": "STRING", "enum": list(values)}


STR = {"type": "STRING"}
QUOTES = arr(obj(segment_id=STR, quote=STR))


def run_step(client: LLMClient, prompt: str, payload: dict, schema: dict, model: type[T]) -> T:
    system = (PROMPTS / f"{prompt}.md").read_text(encoding="utf-8")
    raw = client.generate(system, json.dumps(payload, ensure_ascii=False), schema)
    return model.model_validate_json(raw)
