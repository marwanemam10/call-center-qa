"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.index."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import httpx
import numpy as np
import pytest

from ai.SOP_Compliance_RAG_Agent.semantic_search.index import (
    DeepInfraEmbedder,
    Hit,
    KBIndex,
    SentenceTransformerEmbedder,
    StaleIndexError,
    build_index,
    create_embedder,
    get_model_prefixes,
)

CHUNKS_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")


class FakeEmbedder:
    """Deterministic bag-of-trigrams embedder for fast unit tests (no network)."""

    backend_name = "fake"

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

    assert meta["backend"] == "fake"
    assert meta["model"] == "fake-trigram"
    assert meta["chunk_count"] == 101
    assert meta["dim"] == 128
    assert (idx_dir / "embeddings.npy").exists()
    assert (idx_dir / "ids.json").exists()
    assert (idx_dir / "meta.json").exists()

    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    hits = index.search("غرامة التأخير 2% بحد أدنى 30 جنيه", kb_key="LOAN_INSTALLMENT", k=5)
    assert len(hits) > 0
    assert all(isinstance(h, Hit) for h in hits)
    assert all(h.metadata["kb_key"] == "LOAN_INSTALLMENT" for h in hits)
    assert hits[0].metadata["item_id"] == "LI-F03"

    hits_with_global = index.search(
        "التحقق من هوية العميل بالبيانات الأساسية",
        kb_key="LOAN_INSTALLMENT",
        k=10,
        include_global=True,
    )
    assert any(h.metadata["kb_key"] == "GLOBAL" for h in hits_with_global)
    assert all(h.metadata["kb_key"] in {"LOAN_INSTALLMENT", "GLOBAL"} for h in hits_with_global)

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

    with chunks_copy.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {"chunk_id": "EXTRA::1", "text": "x", "embed_text": "x", "metadata": {"kb_version": "1"}}
            )
            + "\n"
        )

    with pytest.raises(StaleIndexError, match="Stale index"):
        KBIndex.load(idx_dir, chunks_path=chunks_copy, embedder=embedder)


def test_deepinfra_missing_key_raises(monkeypatch):
    monkeypatch.setattr("ai.SOP_Compliance_RAG_Agent.semantic_search.index.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delenv("DEEPINFRA_API_KEY", raising=False)
    monkeypatch.delenv("RAQEEB_EMBED_BACKEND", raising=False)
    with pytest.raises(ValueError, match="DEEPINFRA_API_KEY"):
        create_embedder()


def test_deepinfra_batching_retries_and_disk_cache(tmp_path: Path, monkeypatch):
    calls: list[list[str]] = []
    attempt_counter = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempt_counter["n"] += 1
        if attempt_counter["n"] == 1:
            return httpx.Response(429, json={"error": "rate_limit"})
        body = json.loads(request.content.decode("utf-8"))
        inputs = body["input"]
        calls.append(inputs)
        data = [
            {"index": i, "embedding": [float(i + 1), 3.0, 4.0]}
            for i in range(len(inputs))
        ]
        return httpx.Response(200, json={"data": data})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr("httpx.Client", mock_client)
    monkeypatch.setattr("time.sleep", lambda _: None)

    emb = DeepInfraEmbedder(
        api_key="dummy-key",
        cache_dir=tmp_path / "cache",
        batch_size=32,
        max_retries=3,
    )

    texts = [f"نص تجريبي {i}" for i in range(35)]
    vecs1 = emb.embed_passages(texts)
    assert vecs1.shape == (35, 3)
    assert np.allclose(np.linalg.norm(vecs1, axis=1), 1.0)
    # 35 texts -> 2 batches (32 + 3), first batch retried once on 429
    assert [len(c) for c in calls] == [32, 3]

    # Second run must hit disk cache and make 0 HTTP calls
    calls.clear()
    vecs2 = emb.embed_passages(texts)
    assert calls == []
    assert np.allclose(vecs1, vecs2)

    monkeypatch.setenv("RAQEEB_EMBED_BACKEND", "local")
    assert isinstance(create_embedder(), SentenceTransformerEmbedder)


@pytest.mark.api
def test_live_deepinfra_api_single_query(tmp_path: Path):
    emb = DeepInfraEmbedder(cache_dir=tmp_path / "cache")
    vec = emb.embed_query("غرامة التأخير على قسط القرض كام؟")
    assert vec.ndim == 1
    assert vec.shape[0] > 0
    assert np.isclose(np.linalg.norm(vec), 1.0, atol=1e-4)


@pytest.mark.slow
def test_real_bge_m3_index_and_search(tmp_path: Path):
    idx_dir = tmp_path / "bge_index"
    build_index(
        chunks_path=CHUNKS_PATH,
        out_dir=idx_dir,
        embedder=SentenceTransformerEmbedder(model_name="BAAI/bge-m3"),
    )
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH)
    hits = index.search("غرامة التأخير على قسط القرض كام؟", kb_key="LOAN_INSTALLMENT", k=3)
    assert any(h.metadata["item_id"] == "LI-F03" for h in hits)
