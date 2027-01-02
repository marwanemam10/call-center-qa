"""CLI to build deterministic RAG chunks from raqeeb_kb.yaml."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import chunk_kb, load_kb, write_jsonl

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PKG_ROOT = Path(__file__).resolve().parent

DEFAULT_KB_PATH = _REPO_ROOT / "ai" / "kb" / "raqeeb_kb.yaml"
DEFAULT_OUT_DIR = _PKG_ROOT / "data"


def build_chunks(
    kb_path: Path = DEFAULT_KB_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> tuple[list[dict], list[dict]]:
    """Build kb_chunks.jsonl and kb_excluded.jsonl from kb_path."""
    kb = load_kb(kb_path)
    chunks, excluded = chunk_kb(kb)
    write_jsonl(out_dir / "kb_chunks.jsonl", chunks)
    write_jsonl(out_dir / "kb_excluded.jsonl", excluded)
    return chunks, excluded


def main() -> None:
    parser = argparse.ArgumentParser(description="Build RAQEEB KB chunks.")
    parser.add_argument("--kb", type=Path, default=DEFAULT_KB_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    chunks, excluded = build_chunks(args.kb, args.out_dir)

    counts = Counter(c["metadata"]["section_type"] for c in chunks)
    lengths = [len(c["text"]) for c in chunks]
    print(f"Total chunks: {len(chunks)}, excluded: {len(excluded)}")
    for stype in ("global_step", "global_pitfall", "required_step", "fact", "pitfall", "override"):
        print(f"  {stype}: {counts[stype]}")
    if lengths:
        print(f"Longest chunk (chars): {max(lengths)}")
        print(f"Shortest chunk (chars): {min(lengths)}")


if __name__ == "__main__":
    main()
