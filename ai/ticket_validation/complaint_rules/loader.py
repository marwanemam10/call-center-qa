from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

RULES_PATH = Path(__file__).with_name("rules.yaml")


class Condition(BaseModel):
    id: str
    evidence_from: Literal["customer", "agent", "any"] = "any"
    text: str


class Rule(BaseModel):
    id: str
    name: str
    enabled: bool = True
    applies_when: list[Condition]
    requires: list[Condition] = []


class RuleSet(BaseModel):
    version: str
    mandatory_rules_complete: bool
    rules: list[Rule]

    def enabled(self) -> list[Rule]:
        return [r for r in self.rules if r.enabled]


def load_rules(path: Path = RULES_PATH) -> RuleSet:
    return RuleSet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
