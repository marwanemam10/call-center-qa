"""Anti-leakage check: ensure no eval query shares >= 4 consecutive words with any KB item text."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import load_kb

_REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_KB_PATH = _REPO_ROOT / "ai" / "kb" / "raqeeb_kb.yaml"
DEFAULT_QUERIES_PATH = Path(__file__).resolve().parent / "queries_ar.jsonl"

_PUNCT_RE = re.compile(r"[^\w\s]+", re.UNICODE)


def tokenize(text: str, strip_punct: bool = True) -> list[str]:
    cleaned = _PUNCT_RE.sub(" ", text) if strip_punct else text
    return [t for t in cleaned.split() if t]


def ngrams(tokens: list[str], n: int = 4) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def collect_kb_item_texts(kb_path: Path = DEFAULT_KB_PATH) -> list[tuple[str, str]]:
    """Return (item_id, raw_text) for all KB items."""
    kb = load_kb(kb_path)
    items: list[tuple[str, str]] = []
    for s in kb.get("global_steps", []):
        items.append((s["id"], s["text_ar"]))
    for p in kb.get("global_pitfalls", []):
        items.append((p["id"], p["text_ar"]))
    for cat in kb.get("categories", []):
        for s in cat.get("required_steps", []):
            items.append((s["id"], s["text_ar"]))
        for f in cat.get("facts", []):
            items.append((f["id"], f["ar"]))
        for p in cat.get("pitfalls", []):
            items.append((p["id"], p["text_ar"]))
        for ov in cat.get("overrides", []):
            items.append((f"OVERRIDE::{ov['global_step']}", ov["behavior"]))
    return items


def find_leakages(
    queries_path: Path = DEFAULT_QUERIES_PATH,
    kb_path: Path = DEFAULT_KB_PATH,
    n: int = 4,
) -> list[dict[str, str]]:
    """Return list of leakage violations (query sharing >= n consecutive words with KB text)."""
    kb_items = collect_kb_item_texts(kb_path)
    kb_ngrams_raw: list[tuple[str, set[tuple[str, ...]]]] = [
        (iid, ngrams(tokenize(txt, strip_punct=False), n)) for iid, txt in kb_items
    ]
    kb_ngrams_clean: list[tuple[str, set[tuple[str, ...]]]] = [
        (iid, ngrams(tokenize(txt, strip_punct=True), n)) for iid, txt in kb_items
    ]

    violations: list[dict[str, str]] = []
    with queries_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            q_raw = ngrams(tokenize(row["query"], strip_punct=False), n)
            q_clean = ngrams(tokenize(row["query"], strip_punct=True), n)
            for (iid, raw_set), (_, clean_set) in zip(kb_ngrams_raw, kb_ngrams_clean):
                overlap = (q_raw & raw_set) | (q_clean & clean_set)
                if overlap:
                    sample = " ".join(next(iter(overlap)))
                    violations.append(
                        {
                            "qid": row["qid"],
                            "item_id": iid,
                            "overlap": sample,
                            "query": row["query"],
                        }
                    )
                    break
    return violations


def main() -> None:
    parser = argparse.ArgumentParser(description="Check 4-gram leakage against KB.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_PATH)
    parser.add_argument("--kb", type=Path, default=DEFAULT_KB_PATH)
    args = parser.parse_args()

    violations = find_leakages(args.queries, args.kb)
    print(f"Checked queries in {args.queries}: {len(violations)} leakage violations")
    for v in violations:
        print(f"  FAIL {v['qid']} vs {v['item_id']}: '{v['overlap']}' | {v['query']}")
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
