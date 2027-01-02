"""Semantic index and filtered cosine-similarity search for RAQEEB KB chunks."""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
import numpy as np
from dotenv import load_dotenv

from ai.agents.models.audio_agents.Providers import PROVIDERS

_PKG_ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = PROVIDERS["deepinfra_embeddings"]["default_model"]
DEFAULT_BACKEND = "deepinfra"
DEFAULT_CHUNKS_PATH = _PKG_ROOT / "data" / "kb_chunks.jsonl"
DEFAULT_INDEX_DIR = _PKG_ROOT / "data" / "index"
DEFAULT_CACHE_DIR = DEFAULT_INDEX_DIR / "cache"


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
    backend_name: str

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
    """Optional lazy-loading local SentenceTransformer wrapper."""

    backend_name = "local"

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
            # pyrefly: ignore[missing-import]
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


class DeepInfraEmbedder:
    """DeepInfra OpenAI-compatible embeddings client with batching, retries, and disk cache."""

    backend_name = "deepinfra"

    def __init__(
        self,
        model_name: str | None = None,
        api_url: str | None = None,
        api_key: str | None = None,
        cache_dir: Path | None = DEFAULT_CACHE_DIR,
        batch_size: int = 32,
        timeout: float = 60.0,
        max_retries: int = 3,
        query_prefix: str | None = None,
        passage_prefix: str | None = None,
    ) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        load_dotenv(repo_root / ".env", override=False)
        load_dotenv(repo_root / "backend" / ".env", override=False)
        cfg = PROVIDERS["deepinfra_embeddings"]
        env_key = cfg["env_key"]
        self.model_name = model_name or os.environ.get("RAQEEB_EMBED_MODEL", cfg["default_model"])
        self.api_url = api_url or os.environ.get("RAQEEB_EMBED_API_URL", cfg["url"])
        self._api_key = api_key if api_key is not None else os.environ.get(env_key, "")
        if not self._api_key:
            raise ValueError(
                f"{env_key} is missing. Set it in your environment or .env file."
            )
        self.cache_dir = cache_dir
        self.batch_size = batch_size
        self.timeout = timeout
        self.max_retries = max_retries
        default_qp, default_pp = get_model_prefixes(self.model_name)
        self.query_prefix = default_qp if query_prefix is None else query_prefix
        self.passage_prefix = default_pp if passage_prefix is None else passage_prefix

    def _cache_path(self, text: str) -> Path | None:
        if self.cache_dir is None:
            return None
        digest = hashlib.sha256(f"{self.model_name}\0{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.npy"

    def _post_batch(self, client: httpx.Client, batch: list[str]) -> np.ndarray:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        payload = {"model": self.model_name, "input": batch}

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = client.post(self.api_url, headers=headers, json=payload)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(
                        f"Retryable HTTP {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                body = resp.json()
                data = sorted(body["data"], key=lambda d: d["index"])
                return l2_normalize(np.array([d["embedding"] for d in data], dtype=np.float32))
            except (httpx.HTTPStatusError, httpx.TransportError) as exc:
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code not in (
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise RuntimeError(
                        f"DeepInfra API error HTTP {exc.response.status_code}"
                    ) from exc
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(2**attempt)
        raise RuntimeError(f"DeepInfra API failed after {self.max_retries + 1} attempts") from last_exc

    def _embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)

        results: list[np.ndarray | None] = [None] * len(texts)
        missing_indices: list[int] = []

        for idx, txt in enumerate(texts):
            cpath = self._cache_path(txt)
            if cpath is not None and cpath.exists():
                results[idx] = np.load(cpath)
            else:
                missing_indices.append(idx)

        if missing_indices:
            if self.cache_dir is not None:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
            with httpx.Client(timeout=self.timeout) as client:
                for start in range(0, len(missing_indices), self.batch_size):
                    batch_idxs = missing_indices[start : start + self.batch_size]
                    batch_texts = [texts[i] for i in batch_idxs]
                    vecs = self._post_batch(client, batch_texts)
                    for local_i, orig_i in enumerate(batch_idxs):
                        vec = l2_normalize(vecs[local_i])
                        results[orig_i] = vec
                        cpath = self._cache_path(texts[orig_i])
                        if cpath is not None:
                            np.save(cpath, vec.astype(np.float32))

        return np.vstack([r for r in results if r is not None]).astype(np.float32)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        prefixed = [f"{self.passage_prefix}{t}" for t in texts]
        return self._embed_texts(prefixed)

    def embed_query(self, text: str) -> np.ndarray:
        prefixed = f"{self.query_prefix}{text}"
        return self._embed_texts([prefixed])[0]


def create_embedder(model_name: str | None = None, backend: str | None = None) -> Embedder:
    """Create an embedder selected by `RAQEEB_EMBED_BACKEND` (default 'deepinfra')."""
    chosen = (backend or os.environ.get("RAQEEB_EMBED_BACKEND", DEFAULT_BACKEND)).strip().lower()
    if chosen == "deepinfra":
        return DeepInfraEmbedder(model_name=model_name)
    if chosen == "local":
        return SentenceTransformerEmbedder(model_name=model_name)
    raise ValueError(f"Unknown embed backend: {chosen!r} (expected 'deepinfra' or 'local')")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def get_index_status(
    out_dir: Path = DEFAULT_INDEX_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
) -> tuple[str, dict[str, Any] | None]:
    """Return ('built' | 'stale' | 'missing', meta_dict) for the on-disk index."""
    meta_path = out_dir / "meta.json"
    if not meta_path.exists() or not (out_dir / "embeddings.npy").exists():
        return "missing", None
    with meta_path.open("r", encoding="utf-8") as f:
        meta = json.load(f)
    if not chunks_path.exists():
        return "stale", meta
    if sha256_file(chunks_path) != meta.get("chunks_sha256"):
        return "stale", meta
    return "built", meta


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
        "backend": getattr(embedder, "backend_name", "custom"),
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
            self._embedder = create_embedder(
                model_name=self.meta["model"],
                backend=self.meta.get("backend"),
            )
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
