"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.eval (leakage check, query set invariants, and eval pipeline)."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import list_kb_keys
from ai.SOP_Compliance_RAG_Agent.semantic_search.eval.check_leakage import find_leakages
from ai.SOP_Compliance_RAG_Agent.semantic_search.eval.eval_retrieval import (
    evaluate_index,
    load_queries,
    make_variant_index,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import load_chunks
from test_index import FakeEmbedder

KB_PATH = Path("ai/kb/raqeeb_kb.yaml")
CHUNKS_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")
QUERIES_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/eval/queries_ar.jsonl")


def test_eval_queries_structure_and_zero_leakage():
    queries = load_queries(QUERIES_PATH)
    kb_keys = set(list_kb_keys(KB_PATH))

    assert len(queries) >= 70
    assert len(queries) == 84

    by_cat_split = Counter((q["kb_key"], q["split"]) for q in queries)
    for k in kb_keys:
        assert by_cat_split[(k, "dev")] == 3
        assert by_cat_split[(k, "test")] == 3

    violations = find_leakages(QUERIES_PATH, KB_PATH, n=4)
    assert violations == []


def test_eval_pipeline_runs_with_fake_embedder():
    chunks = load_chunks(CHUNKS_PATH)
    queries = load_queries(QUERIES_PATH)
    embedder = FakeEmbedder()

    idx = make_variant_index(chunks, "C", embedder)
    res = evaluate_index(idx, [q for q in queries if q["split"] == "test"], embedder)
    assert res["overall"]["n"] == 42
    assert 0.0 <= res["overall"]["r3"] <= 1.0
    assert 0.0 <= res["overall"]["top1"] <= 1.0
