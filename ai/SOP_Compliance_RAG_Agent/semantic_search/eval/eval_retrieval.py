"""Evaluate RAQEEB semantic retrieval: in-category recall/MRR, routing accuracy, and ablation."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ai.SOP_Compliance_RAG_Agent.semantic_search.index import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_INDEX_DIR,
    Embedder,
    KBIndex,
    build_index,
    create_embedder,
    l2_normalize,
    load_chunks,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_QUERIES_PATH = _EVAL_DIR / "queries_ar.jsonl"
DEFAULT_TAXONOMY_PATH = _REPO_ROOT / "ai" / "kb" / "seed_ticket_taxonomy.csv"
DEFAULT_TICKETS_PATH = _REPO_ROOT / "ai" / "kb" / "sample_tickets.csv"


def load_queries(path: Path = DEFAULT_QUERIES_PATH) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def extract_raw_text(chunk: dict[str, Any]) -> str:
    """Variant A: raw item text without category/kind/severity prefix or metadata."""
    item = json.loads(chunk["metadata"]["item_json"])
    if chunk["metadata"]["section_type"] == "override":
        return f"{item['global_step']}: {item['behavior']}"
    return str(item.get("text_ar") or item.get("ar") or "")


def make_variant_index(
    chunks: list[dict[str, Any]],
    variant: str,
    embedder: Embedder,
) -> KBIndex:
    """Build an in-memory KBIndex for variant A (raw), B (text), or C (embed_text)."""
    if variant == "A":
        texts = [extract_raw_text(c) for c in chunks]
    elif variant == "B":
        texts = [c["text"] for c in chunks]
    elif variant == "C":
        texts = [c["embed_text"] for c in chunks]
    else:
        raise ValueError(f"Unknown variant: {variant}")

    embeddings = l2_normalize(embedder.embed_passages(texts))
    meta = {
        "model": embedder.model_name,
        "dim": int(embeddings.shape[1]),
        "variant": variant,
    }
    return KBIndex(embeddings=embeddings, chunks=chunks, meta=meta, embedder=embedder)


def _majority_category(hits: list[Any]) -> str | None:
    if not hits:
        return None
    counts = Counter(h.metadata["kb_key"] for h in hits)
    # Tie-break by total score across hits for that category, then first appearance
    score_sums: dict[str, float] = defaultdict(float)
    for h in hits:
        score_sums[h.metadata["kb_key"]] += h.score
    return max(counts.keys(), key=lambda k: (counts[k], score_sums[k]))


def evaluate_index(
    index: KBIndex,
    queries: list[dict[str, Any]],
    embedder: Embedder,
) -> dict[str, Any]:
    """Compute in-category recall@1/3/5, MRR, and unfiltered routing accuracy."""
    per_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    records: list[dict[str, Any]] = []

    for q in queries:
        expected = set(q["expected_ids"])
        # In-category filtered retrieval (rank all items in category for exact MRR)
        cat_hits = index.search(q["query"], kb_key=q["kb_key"], k=100, embedder=embedder)
        cat_ids = [h.metadata["item_id"] for h in cat_hits]

        r1 = len(set(cat_ids[:1]) & expected) / len(expected)
        r3 = len(set(cat_ids[:3]) & expected) / len(expected)
        r5 = len(set(cat_ids[:5]) & expected) / len(expected)
        mrr = 0.0
        for rank, iid in enumerate(cat_ids, start=1):
            if iid in expected:
                mrr = 1.0 / rank
                break

        # Unfiltered routing
        route_hits = index.search(q["query"], kb_key=None, k=5, embedder=embedder)
        top1_cat = route_hits[0].metadata["kb_key"] if route_hits else None
        maj5_cat = _majority_category(route_hits)
        top1_ok = 1.0 if top1_cat == q["kb_key"] else 0.0
        maj5_ok = 1.0 if maj5_cat == q["kb_key"] else 0.0

        rec = {
            "qid": q["qid"],
            "kb_key": q["kb_key"],
            "split": q["split"],
            "style": q["style"],
            "query": q["query"],
            "expected_ids": q["expected_ids"],
            "r1": r1,
            "r3": r3,
            "r5": r5,
            "mrr": mrr,
            "top1_ok": top1_ok,
            "maj5_ok": maj5_ok,
            "top3_retrieved": cat_ids[:3],
            "top1_routed_cat": top1_cat,
            "top5_routed_cats": [h.metadata["kb_key"] for h in route_hits],
        }
        records.append(rec)
        per_cat[q["kb_key"]].append(rec)

    def _agg(rows: list[dict[str, Any]]) -> dict[str, float]:
        n = len(rows)
        if n == 0:
            return {"n": 0, "r1": 0.0, "r3": 0.0, "r5": 0.0, "mrr": 0.0, "top1": 0.0, "maj5": 0.0}
        return {
            "n": n,
            "r1": sum(r["r1"] for r in rows) / n,
            "r3": sum(r["r3"] for r in rows) / n,
            "r5": sum(r["r5"] for r in rows) / n,
            "mrr": sum(r["mrr"] for r in rows) / n,
            "top1": sum(r["top1_ok"] for r in rows) / n,
            "maj5": sum(r["maj5_ok"] for r in rows) / n,
        }

    return {
        "overall": _agg(records),
        "per_category": {k: _agg(v) for k, v in sorted(per_cat.items())},
        "records": records,
    }


def eval_sample_tickets(
    index: KBIndex,
    embedder: Embedder,
    tickets_path: Path = DEFAULT_TICKETS_PATH,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
) -> dict[str, Any] | None:
    """Run unfiltered top-1 routing sanity check if sample_tickets.csv exists."""
    if not tickets_path.exists():
        return None

    with taxonomy_path.open("r", encoding="utf-8") as f:
        sub_to_key: dict[str, str] = {}
        for idx, row in enumerate(csv.DictReader(f), start=1):
            sub_to_key[str(idx)] = row["kb_key"]
            sub_to_key[row["subcategory_name"]] = row["kb_key"]

    with tickets_path.open("r", encoding="utf-8") as f:
        tickets = list(csv.DictReader(f))

    mismatches = []
    correct = 0
    for t in tickets:
        expected_key = sub_to_key.get(str(t.get("subcategory_id", "")))
        hits = index.search(t["description"], kb_key=None, k=1, embedder=embedder)
        pred_key = hits[0].metadata["kb_key"] if hits else None
        if pred_key == expected_key:
            correct += 1
        else:
            mismatches.append(
                {
                    "id": t.get("id"),
                    "subcategory_id": t.get("subcategory_id"),
                    "expected_key": expected_key,
                    "predicted_key": pred_key,
                    "description": t.get("description"),
                }
            )
    return {
        "total": len(tickets),
        "correct": correct,
        "top1_acc": correct / len(tickets) if tickets else 0.0,
        "mismatches": mismatches,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate RAQEEB RAG retrieval.")
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_PATH)
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--out", type=Path, default=_EVAL_DIR / "results.json")
    args = parser.parse_args()

    chunks = load_chunks(args.chunks)
    queries = load_queries(args.queries)
    embedder = create_embedder(model_name=args.model)

    # Ensure persistent index for Variant C is built and verified
    build_index(chunks_path=args.chunks, out_dir=args.index_dir, embedder=embedder)
    _ = KBIndex.load(args.index_dir, chunks_path=args.chunks, embedder=embedder)

    results: dict[str, Any] = {"model": embedder.model_name, "ablation": {}}
    for variant in ("A", "B", "C"):
        idx = make_variant_index(chunks, variant, embedder)
        dev_res = evaluate_index(idx, [q for q in queries if q["split"] == "dev"], embedder)
        test_res = evaluate_index(idx, [q for q in queries if q["split"] == "test"], embedder)
        results["ablation"][variant] = {"dev": dev_res, "test": test_res}

        d, t = dev_res["overall"], test_res["overall"]
        print(
            f"Variant {variant} | DEV:  R@1={d['r1']:.3f} R@3={d['r3']:.3f} R@5={d['r5']:.3f} "
            f"MRR={d['mrr']:.3f} Route@1={d['top1']:.3f} Maj@5={d['maj5']:.3f}"
        )
        print(
            f"Variant {variant} | TEST: R@1={t['r1']:.3f} R@3={t['r3']:.3f} R@5={t['r5']:.3f} "
            f"MRR={t['mrr']:.3f} Route@1={t['top1']:.3f} Maj@5={t['maj5']:.3f}"
        )

    c_idx = KBIndex.load(args.index_dir, chunks_path=args.chunks, embedder=embedder)
    results["sample_tickets"] = eval_sample_tickets(c_idx, embedder)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"Saved detailed results to {args.out}")


if __name__ == "__main__":
    main()
