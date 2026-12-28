"""Tests for ai.rag.index."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from ai.rag.index import (
    APIEmbedder,
    Hit,
    KBIndex,
    SentenceTransformerEmbedder,
    StaleIndexError,
    build_index,
    create_embedder,
    get_model_prefixes,
)

CHUNKS_PATH = Path("ai/rag/data/kb_chunks.jsonl")


class FakeEmbedder:
    """Deterministic bag-of-trigrams embedder for fast unit tests (no downloads)."""

    def __init__(self, model_name: str = "fake-trigram", dim: int = 128) -> None:
        self.model_name = model_name
        self.dim = dim

    def _embed_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = text.strip()
        for i in range(max(1, len(cleaned) - 2)):
            tri = cleaned[i : i + 3]
            bucket = int(hashlib.md5(tri.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[bucket] += 1.0
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 0.0 else vec

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return np.vstack([self._embed_one(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed_one(text)


def test_model_prefixes():
    assert get_model_prefixes("BAAI/bge-m3") == ("", "")
    assert get_model_prefixes("intfloat/multilingual-e5-large") == ("query: ", "passage: ")


def test_build_load_and_filtered_search(tmp_path: Path):
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    meta = build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)

    assert meta["chunk_count"] == 101
    assert meta["dim"] == 128
    assert (idx_dir / "embeddings.npy").exists()
    assert (idx_dir / "ids.json").exists()
    assert (idx_dir / "meta.json").exists()

    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    # Filtered search restricts strictly to kb_key
    hits = index.search("غرامة التأخير 2% بحد أدنى 30 جنيه", kb_key="LOAN_INSTALLMENT", k=5)
    assert len(hits) > 0
    assert all(isinstance(h, Hit) for h in hits)
    assert all(h.metadata["kb_key"] == "LOAN_INSTALLMENT" for h in hits)
    assert hits[0].metadata["item_id"] == "LI-F03"

    # include_global=True allows GLOBAL alongside kb_key
    hits_with_global = index.search(
        "التحقق من هوية العميل بالبيانات الأساسية",
        kb_key="LOAN_INSTALLMENT",
        k=10,
        include_global=True,
    )
    assert any(h.metadata["kb_key"] == "GLOBAL" for h in hits_with_global)
    assert all(h.metadata["kb_key"] in {"LOAN_INSTALLMENT", "GLOBAL"} for h in hits_with_global)

    # section_types filter
    step_hits = index.search(
        "مراجعة بيانات القرض",
        kb_key="LOAN_INSTALLMENT",
        k=5,
        section_types={"required_step"},
    )
    assert len(step_hits) > 0
    assert all(h.metadata["section_type"] == "required_step" for h in step_hits)


def test_stale_index_raises(tmp_path: Path):
    chunks_copy = tmp_path / "kb_chunks.jsonl"
    shutil.copy(CHUNKS_PATH, chunks_copy)

    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=chunks_copy, out_dir=idx_dir, embedder=embedder)

    # Mutate chunks file -> hash mismatch must raise StaleIndexError
    with chunks_copy.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"chunk_id": "EXTRA::1", "text": "x", "embed_text": "x", "metadata": {"kb_version": "1"}}) + "\n")

    with pytest.raises(StaleIndexError, match="Stale index"):
        KBIndex.load(idx_dir, chunks_path=chunks_copy, embedder=embedder)


def test_api_embedder_and_create_embedder(monkeypatch):
    class _FakeResponse:
        def __init__(self, payload: dict) -> None:
            self._data = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    seen: dict = {}

    def fake_urlopen(req, timeout=60.0):
        seen["url"] = req.full_url
        seen["auth"] = req.headers.get("Authorization")
        body = json.loads(req.data.decode("utf-8"))
        seen["model"] = body["model"]
        # Return out-of-order indices to verify sorting by index
        return _FakeResponse(
            {
                "data": [
                    {"index": 1, "embedding": [0.0, 3.0, 4.0]},
                    {"index": 0, "embedding": [3.0, 0.0, 4.0]},
                ]
            }
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setenv("RAQEEB_EMBED_API_URL", "https://example.com/v1")
    monkeypatch.setenv("RAQEEB_EMBED_API_KEY", "test-key")
    monkeypatch.setenv("RAQEEB_EMBED_MODEL", "SovereignEG/embeddinggemma-300m")

    emb = create_embedder()
    assert isinstance(emb, APIEmbedder)
    vecs = emb.embed_passages(["a", "b"])
    assert seen["url"] == "https://example.com/v1/embeddings"
    assert seen["auth"] == "Bearer test-key"
    assert seen["model"] == "SovereignEG/embeddinggemma-300m"
    assert vecs.shape == (2, 3)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0)

    monkeypatch.delenv("RAQEEB_EMBED_API_URL")
    monkeypatch.delenv("RAQEEB_EMBED_API_KEY")
    assert isinstance(create_embedder(), SentenceTransformerEmbedder)


@pytest.mark.slow
def test_real_bge_m3_index_and_search(tmp_path: Path):
    idx_dir = tmp_path / "bge_index"
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, model_name="BAAI/bge-m3")
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH)
    hits = index.search("غرامة التأخير على قسط القرض كام؟", kb_key="LOAN_INSTALLMENT", k=3)
    assert any(h.metadata["item_id"] == "LI-F03" for h in hits)
