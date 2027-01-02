"""Tests that AgentInput reference schema and example stay in sync with the model."""
from __future__ import annotations

import json
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput

EXAMPLES_DIR = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/examples")


def test_agent_input_schema_matches_model():
    schema_path = EXAMPLES_DIR / "agent_input.schema.json"
    assert schema_path.exists()
    committed = json.loads(schema_path.read_text(encoding="utf-8"))
    assert committed == AgentInput.model_json_schema()


def test_call_1_agent_input_example_valid():
    example_path = EXAMPLES_DIR / "call-1.agent_input.json"
    assert example_path.exists()
    data = json.loads(example_path.read_text(encoding="utf-8"))
    parsed = AgentInput.model_validate(data)
    assert parsed.kb_key == "LOAN_INSTALLMENT"
