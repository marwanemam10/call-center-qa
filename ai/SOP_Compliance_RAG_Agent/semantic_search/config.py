"""Shared RAG configuration used by both the Agent 1 pipeline and the demo UI."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel

from ai.agents.models.audio_agents.Providers import PROVIDERS

DEFAULT_EMBED_MODEL = PROVIDERS["deepinfra_embeddings"]["default_model"]


_REPO_ROOT = Path(__file__).resolve().parents[3]
_PKG_ROOT = Path(__file__).resolve().parent
_SOP_ROOT = _PKG_ROOT.parent


class RAGConfig(BaseModel):
    """Single source of truth for RAG & call-analysis settings."""

    kb_path: Path = _REPO_ROOT / "ai" / "kb" / "raqeeb_kb.yaml"
    chunks_path: Path = _PKG_ROOT / "data" / "kb_chunks.jsonl"
    index_dir: Path = _PKG_ROOT / "data" / "index"
    results_path: Path = _PKG_ROOT / "eval" / "results.json"
    samples_dir: Path = _SOP_ROOT / "demo" / "samples"

    embed_backend: str = os.environ.get("RAQEEB_EMBED_BACKEND", "deepinfra")
    embed_model: str = os.environ.get("RAQEEB_EMBED_MODEL", DEFAULT_EMBED_MODEL)

    window_size: int = int(os.environ.get("RAQEEB_WINDOW_SIZE", "12"))
    window_stride: int = int(os.environ.get("RAQEEB_WINDOW_STRIDE", "6"))
    evidence_top_n: int = int(os.environ.get("RAQEEB_EVIDENCE_TOP_N", "2"))
    facts_top_n: int = int(os.environ.get("RAQEEB_FACTS_TOP_N", "5"))
    conflict_top_k: int = int(os.environ.get("RAQEEB_CONFLICT_TOP_K", "3"))

    target_r3: float = 0.90
    target_route1: float = 0.80
    timestamp_tolerance_s: float = 0.05


def get_config() -> RAGConfig:
    """Return a fresh RAGConfig reading current environment variables."""
    return RAGConfig(
        embed_backend=os.environ.get("RAQEEB_EMBED_BACKEND", "deepinfra"),
        embed_model=os.environ.get("RAQEEB_EMBED_MODEL", DEFAULT_EMBED_MODEL),
        window_size=int(os.environ.get("RAQEEB_WINDOW_SIZE", "12")),
        window_stride=int(os.environ.get("RAQEEB_WINDOW_STRIDE", "6")),
        evidence_top_n=int(os.environ.get("RAQEEB_EVIDENCE_TOP_N", "2")),
        facts_top_n=int(os.environ.get("RAQEEB_FACTS_TOP_N", "5")),
        conflict_top_k=int(os.environ.get("RAQEEB_CONFLICT_TOP_K", "3")),
    )
