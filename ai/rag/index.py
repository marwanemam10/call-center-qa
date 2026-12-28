"""Semantic index and filtered cosine-similarity search for RAQEEB KB chunks."""
from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_API_URL = "https://api.openai.com/v1/embeddings"
DEFAULT_CHUNKS_PATH = Path("ai/rag/data/kb_chunks.jsonl")
DEFAULT_INDEX_DIR = Path("ai/rag/data/index")


class StaleIndexError(RuntimeError):
    """Raised when the index's chunks_sha256 does not match the chunks file."""


@dataclass(frozen=True)
class Hit:
    """Single search result returned by KBIndex.search."""

    chunk_id: str
    score: float
    text: str
    metadata: dict[str, Any]


class Embedder(Protocol):
    """Minimal embedding interface so tests can swap in a deterministic fake."""

    model_name: str

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        """Embed a list of passage strings into L2-normalized float32 vectors."""

    def embed_query(self, text: str) -> np.ndarray:
        """Embed a single query string into an L2-normalized 1D float32 vector."""


def get_model_prefixes(model_name: str) -> tuple[str, str]:
    """Return (query_prefix, passage_prefix) for known model families."""
    lower = model_name.lower()
    if "multilingual-e5" in lower or "/e5-" in lower or lower.startswith("e5-"):
        return ("query: ", "passage: ")
    return ("", "")


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize 1D or 2D float32 array safely."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return arr / norm if norm > 0.0 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms > 0.0, norms, 1.0)
    return arr / norms


class SentenceTransformerEmbedder:
    """Lazy-loading SentenceTransformer wrapper with per-model prefixes."""

    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
        query_prefix: str | None = None,
        passage_prefix: str | None = None,
    ) -> None:
        self.model_name = model_name or os.environ.get("RAQEEB_EMBED_MODEL", DEFAULT_MODEL)
        self.device = device or os.environ.get("RAQEEB_DEVICE", "cpu")
        default_qp, default_pp = get_model_prefixes(self.model_name)
        self.query_prefix = default_qp if query_prefix is None else query_prefix
        self.passage_prefix = default_pp if passage_prefix is None else passage_prefix
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        model = self._get_model()
        prefixed = [f"{self.passage_prefix}{t}" for t in texts]
        vecs = model.encode(prefixed, normalize_embeddings=True, convert_to_numpy=True)
        return l2_normalize(vecs)

    def embed_query(self, text: str) -> np.ndarray:
        model = self._get_model()
        prefixed = f"{self.query_prefix}{text}"
        vec = model.encode([prefixed], normalize_embeddings=True, convert_to_numpy=True)[0]
        return l2_normalize(vec)


class APIEmbedder:
    """OpenAI-compatible /v1/embeddings HTTP client (zero extra dependencies)."""

    def __init__(
        self,
        model_name: str | None = None,
        api_url: str | None = None,
        api_key: str | None = None,
        query_prefix: str | None = None,
        passage_prefix: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.model_name = model_name or os.environ.get("RAQEEB_EMBED_MODEL", DEFAULT_MODEL)
        raw_url = (api_url or os.environ.get("RAQEEB_EMBED_API_URL", DEFAULT_API_URL)).rstrip("/")
        self.api_url = raw_url if raw_url.endswith("/embeddings") else f"{raw_url}/embeddings"
        self.api_key = api_key if api_key is not None else os.environ.get("RAQEEB_EMBED_API_KEY", "")
        if not self.api_key:
            raise ValueError("RAQEEB_EMBED_API_KEY is required when using APIEmbedder.")
        default_qp, default_pp = get_model_prefixes(self.model_name)
        env_qp = os.environ.get("RAQEEB_QUERY_PREFIX")
        env_pp = os.environ.get("RAQEEB_PASSAGE_PREFIX")
        self.query_prefix = env_qp if query_prefix is None and env_qp is not None else (default_qp if query_prefix is None else query_prefix)
        self.passage_prefix = env_pp if passage_prefix is None and env_pp is not None else (default_pp if passage_prefix is None else passage_prefix)
        self.timeout = timeout

    def _post_embeddings(self, inputs: list[str]) -> np.ndarray:
        payload = json.dumps({"model": self.model_name, "input": inputs}).encode("utf-8")
        req = urllib.request.Request(
            self.api_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Embedding API HTTP {exc.code}: {detail}") from exc

        data = sorted(body["data"], key=lambda d: d["index"])
        return l2_normalize(np.array([d["embedding"] for d in data], dtype=np.float32))

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        prefixed = [f"{self.passage_prefix}{t}" for t in texts]
        return self._post_embeddings(prefixed)

    def embed_query(self, text: str) -> np.ndarray:
        prefixed = f"{self.query_prefix}{text}"
        return self._post_embeddings([prefixed])[0]


def create_embedder(model_name: str | None = None, backend: str | None = None) -> Embedder:
    """Create an API or local SentenceTransformer embedder from arguments/env."""
    chosen = (backend or os.environ.get("RAQEEB_EMBED_BACKEND", "")).strip().lower()
    if not chosen:
        chosen = "api" if (os.environ.get("RAQEEB_EMBED_API_KEY") or os.environ.get("RAQEEB_EMBED_API_URL")) else "local"
    if chosen == "api":
        return APIEmbedder(model_name=model_name)
    if chosen == "local":
        return SentenceTransformerEmbedder(model_name=model_name)
    raise ValueError(f"Unknown embed backend: {chosen!r} (expected 'api' or 'local')")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def load_chunks(chunks_path: Path) -> list[dict[str, Any]]:
    """Load JSONL chunks file in deterministic order."""
    with chunks_path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_index(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    out_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
    embedder: Embedder | None = None,
    text_field: str = "embed_text",
) -> dict[str, Any]:
    """Embed chunks from `chunks_path` and persist index artifacts to `out_dir`."""
    chunks = load_chunks(chunks_path)
    if not chunks:
        raise ValueError(f"No chunks found in {chunks_path}")

    if embedder is None:
        embedder = create_embedder(model_name=model_name)

    texts = [c[text_field] for c in chunks]
    embeddings = l2_normalize(embedder.embed_passages(texts))
    ids = [c["chunk_id"] for c in chunks]
    kb_version = str(chunks[0]["metadata"]["kb_version"])

    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / "embeddings.npy", embeddings.astype(np.float32))

    with (out_dir / "ids.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(ids, f, ensure_ascii=False, indent=2)

    meta = {
        "model": embedder.model_name,
        "dim": int(embeddings.shape[1]),
        "kb_version": kb_version,
        "chunk_count": len(chunks),
        "chunks_sha256": sha256_file(chunks_path),
        "chunks_path": str(chunks_path),
        "text_field": text_field,
    }
    with (out_dir / "meta.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    return meta


class KBIndex:
    """In-memory semantic index over RAQEEB KB chunks with pre-ranking metadata filters."""

    def __init__(
        self,
        embeddings: np.ndarray,
        chunks: list[dict[str, Any]],
        meta: dict[str, Any],
        embedder: Embedder | None = None,
    ) -> None:
        self.embeddings = l2_normalize(embeddings)
        self.chunks = chunks
        self.meta = meta
        self._embedder = embedder

    @classmethod
    def load(
        cls,
        out_dir: Path = DEFAULT_INDEX_DIR,
        chunks_path: Path | None = None,
        embedder: Embedder | None = None,
    ) -> KBIndex:
        """Load index from `out_dir`, verifying chunks SHA-256 against `meta.json`."""
        meta_path = out_dir / "meta.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Index metadata not found at {meta_path}")
        with meta_path.open("r", encoding="utf-8") as f:
            meta = json.load(f)

        resolved_chunks = chunks_path or Path(meta["chunks_path"])
        if not resolved_chunks.exists():
            raise StaleIndexError(
                f"Chunks file {resolved_chunks} does not exist; rebuild index."
            )
        current_hash = sha256_file(resolved_chunks)
        if current_hash != meta["chunks_sha256"]:
            raise StaleIndexError(
                f"Stale index at {out_dir}: {resolved_chunks} SHA-256 ({current_hash[:12]}) "
                f"!= meta.json ({meta['chunks_sha256'][:12]}). Rebuild the index."
            )

        with (out_dir / "ids.json").open("r", encoding="utf-8") as f:
            ids = json.load(f)
        embeddings = np.load(out_dir / "embeddings.npy")
        chunks = load_chunks(resolved_chunks)

        if [c["chunk_id"] for c in chunks] != ids or len(chunks) != embeddings.shape[0]:
            raise StaleIndexError(
                f"Index at {out_dir} is inconsistent with {resolved_chunks}. Rebuild the index."
            )

        return cls(embeddings=embeddings, chunks=chunks, meta=meta, embedder=embedder)

    def _get_embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = create_embedder(model_name=self.meta["model"])
        return self._embedder

    def search(
        self,
        query: str,
        kb_key: str | None = None,
        k: int = 5,
        section_types: set[str] | list[str] | tuple[str, ...] | None = None,
        include_global: bool = False,
        embedder: Embedder | None = None,
    ) -> list[Hit]:
        """Search chunks with optional pre-ranking category and section_type filters."""
        if k <= 0:
            return []

        allowed_types = set(section_types) if section_types is not None else None
        candidate_indices: list[int] = []
        for idx, chunk in enumerate(self.chunks):
            meta = chunk["metadata"]
            if kb_key is not None:
                c_key = meta["kb_key"]
                if c_key != kb_key and not (include_global and c_key == "GLOBAL"):
                    continue
            if allowed_types is not None and meta["section_type"] not in allowed_types:
                continue
            candidate_indices.append(idx)

        if not candidate_indices:
            return []

        active_embedder = embedder or self._get_embedder()
        q_vec = l2_normalize(active_embedder.embed_query(query))
        cand_vecs = self.embeddings[candidate_indices]
        scores = cand_vecs @ q_vec

        order = np.argsort(-scores, kind="stable")[:k]
        hits: list[Hit] = []
        for pos in order:
            orig_idx = candidate_indices[int(pos)]
            chunk = self.chunks[orig_idx]
            hits.append(
                Hit(
                    chunk_id=chunk["chunk_id"],
                    score=float(scores[int(pos)]),
                    text=chunk["text"],
                    metadata=chunk["metadata"],
                )
            )
        return hits
