"""Tests for ai.rag.pipeline (prepare_agent_input with FakeEmbedder)."""
from __future__ import annotations

from pathlib import Path

from ai.rag.config import RAGConfig
from ai.rag.index import KBIndex, build_index
from ai.rag.pipeline import AgentInput, prepare_agent_input
from ai.rag.tests.test_index import FakeEmbedder

CALL_1_PATH = Path("ai/demo/samples/call-1.json")
CHUNKS_PATH = Path("ai/rag/data/kb_chunks.jsonl")


def test_prepare_agent_input_end_to_end(tmp_path: Path):
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    cfg = RAGConfig(index_dir=idx_dir)
    agent_input = prepare_agent_input(
        CALL_1_PATH,
        kb_key="LOAN_INSTALLMENT",
        index=index,
        config=cfg,
    )

    assert isinstance(agent_input, AgentInput)
    assert agent_input.kb_key == "LOAN_INSTALLMENT"
    assert agent_input.kb_version == "2026-12-28.2"
    assert agent_input.window_size == cfg.window_size
    assert agent_input.window_stride == cfg.window_stride
    assert len(agent_input.checklist) > 0
    assert all(c.item_id in agent_input.checklist_prompt_text for c in agent_input.checklist)
    assert len(agent_input.evidence_candidates) > 0
    assert len(agent_input.fact_matches) == len(
        [t for t in agent_input.call.turns if t.role == "employee"]
    )
    # Serializes cleanly to JSON without secrets
    dumped = agent_input.model_dump_json()
    assert "LOAN_INSTALLMENT" in dumped
