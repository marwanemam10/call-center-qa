"""Regenerate deterministic Agent 1 reference artefacts under ai/rag/examples/."""
from __future__ import annotations

import json
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput, prepare_agent_input

DEFAULT_CALL_PATH = Path("ai/demo/samples/call-1.json")
DEFAULT_OUT_DIR = Path("ai/rag/examples")


def regenerate(
    call_path: Path = DEFAULT_CALL_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> tuple[Path, Path]:
    """Build call-1.agent_input.json and agent_input.schema.json deterministically."""
    out_dir.mkdir(parents=True, exist_ok=True)

    schema_path = out_dir / "agent_input.schema.json"
    schema = AgentInput.model_json_schema()
    schema_path.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    agent_input = prepare_agent_input(call_path)
    example_path = out_dir / "call-1.agent_input.json"
    example_path.write_text(
        json.dumps(agent_input.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return example_path, schema_path


def main() -> None:
    example_path, schema_path = regenerate()
    print(f"Wrote {example_path}")
    print(f"Wrote {schema_path}")


if __name__ == "__main__":
    main()
