"""Shared RAG configuration used by both the Agent 1 pipeline and the demo UI."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel


class RAGConfig(BaseModel):
    """Single source of truth for RAG & call-analysis settings."""

    kb_path: Path = Path("ai/kb/raqeeb_kb.yaml")
    chunks_path: Path = Path("ai/rag/data/kb_chunks.jsonl")
    index_dir: Path = Path("ai/rag/data/index")
    results_path: Path = Path("ai/rag/eval/results.json")
    samples_dir: Path = Path("ai/demo/samples")

    embed_backend: str = os.environ.get("RAQEEB_EMBED_BACKEND", "deepinfra")
    embed_model: str = os.environ.get("RAQEEB_EMBED_MODEL", "BAAI/bge-m3")

    window_size: int = int(os.environ.get("RAQEEB_WINDOW_SIZE", "12"))
    window_stride: int = int(os.environ.get("RAQEEB_WINDOW_STRIDE", "6"))
    evidence_top_n: int = int(os.environ.get("RAQEEB_EVIDENCE_TOP_N", "2"))
    facts_top_n: int = int(os.environ.get("RAQEEB_FACTS_TOP_N", "5"))

    target_r3: float = 0.90
    target_route1: float = 0.80
    timestamp_tolerance_s: float = 0.05


def get_config() -> RAGConfig:
    """Return a fresh RAGConfig reading current environment variables."""
    return RAGConfig(
        embed_backend=os.environ.get("RAQEEB_EMBED_BACKEND", "deepinfra"),
        embed_model=os.environ.get("RAQEEB_EMBED_MODEL", "BAAI/bge-m3"),
        window_size=int(os.environ.get("RAQEEB_WINDOW_SIZE", "12")),
        window_stride=int(os.environ.get("RAQEEB_WINDOW_STRIDE", "6")),
        evidence_top_n=int(os.environ.get("RAQEEB_EVIDENCE_TOP_N", "2")),
        facts_top_n=int(os.environ.get("RAQEEB_FACTS_TOP_N", "5")),
    )
