"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.chunker and ai.SOP_Compliance_RAG_Agent.semantic_search.build_chunks."""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.build_chunks import build_chunks
from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import chunk_kb, load_kb

KB_PATH = Path("ai/kb/raqeeb_kb.yaml")
TAXONOMY_PATH = Path("ai/kb/seed_ticket_taxonomy.csv")

REQUIRED_METADATA_KEYS = {
    "chunk_id",
    "category_id",
    "kb_key",
    "group",
    "name_ar",
    "name_en",
    "doc_name",
    "kb_version",
    "section_type",
    "item_id",
    "severity",
    "mandatory",
    "applies_when",
    "order",
    "order_matters",
    "product",
    "status",
    "source_section",
    "source_q",
    "source_questions",
    "source_ref",
    "item_json",
}


def test_chunk_counts_and_unique_ids():
    kb = load_kb(KB_PATH)
    chunks, excluded = chunk_kb(kb)

    assert len(chunks) == 101
    assert len(excluded) == 1

    chunk_ids = [c["chunk_id"] for c in chunks]
    assert len(chunk_ids) == len(set(chunk_ids))

    counts = Counter(c["metadata"]["section_type"] for c in chunks)
    assert counts["global_step"] == 4
    assert counts["global_pitfall"] == 3
    assert counts["required_step"] == 23
    assert counts["fact"] == 69
    assert counts["pitfall"] == 1
    assert counts["override"] == 1


def test_verified_only_and_excluded_dn_f04():
    kb = load_kb(KB_PATH)
    chunks, excluded = chunk_kb(kb)

    expected_verified_ids: list[str] = []
    expected_non_verified_ids: list[str] = []

    for item in kb["global_steps"] + kb.get("global_pitfalls", []):
        if item["status"] == "verified":
            expected_verified_ids.append(item["id"])
        else:
            expected_non_verified_ids.append(item["id"])

    for cat in kb["categories"]:
        for item in (
            cat.get("required_steps", [])
            + cat.get("facts", [])
            + cat.get("pitfalls", [])
        ):
            if item["status"] == "verified":
                expected_verified_ids.append(item["id"])
            else:
                expected_non_verified_ids.append(item["id"])

    chunk_item_ids = [
        c["metadata"]["item_id"]
        for c in chunks
        if c["metadata"]["section_type"] != "override"
    ]
    assert sorted(chunk_item_ids) == sorted(expected_verified_ids)
    for bad_id in expected_non_verified_ids:
        assert bad_id not in chunk_item_ids

    assert [e["item_id"] for e in excluded] == ["DN-F04"]


def test_metadata_keys_and_verbatim_text():
    kb = load_kb(KB_PATH)
    chunks, _ = chunk_kb(kb)

    for c in chunks:
        assert REQUIRED_METADATA_KEYS.issubset(c["metadata"].keys())
        assert c["metadata"]["chunk_id"] == c["chunk_id"]
        assert c["metadata"]["kb_key"] == c["metadata"]["category_id"]

    by_id = {c["chunk_id"]: c for c in chunks}

    for step in kb["global_steps"]:
        assert step["text_ar"] in by_id[f"GLOBAL::{step['id']}"]["text"]
    for pit in kb.get("global_pitfalls", []):
        assert pit["text_ar"] in by_id[f"GLOBAL::{pit['id']}"]["text"]

    for cat in kb["categories"]:
        cid = cat["category_id"]
        for step in cat.get("required_steps", []):
            if step["status"] == "verified":
                assert step["text_ar"] in by_id[f"{cid}::{step['id']}"]["text"]
        for fact in cat.get("facts", []):
            if fact["status"] == "verified":
                assert fact["ar"] in by_id[f"{cid}::{fact['id']}"]["text"]
        for pit in cat.get("pitfalls", []):
            if pit["status"] == "verified":
                assert pit["text_ar"] in by_id[f"{cid}::{pit['id']}"]["text"]


def test_g_verify_subitems_and_alternatives():
    kb = load_kb(KB_PATH)
    chunks, _ = chunk_kb(kb)
    by_id = {c["chunk_id"]: c for c in chunks}

    g_verify = by_id["GLOBAL::G-VERIFY"]
    g_verify_src = next(s for s in kb["global_steps"] if s["id"] == "G-VERIFY")

    for sub in g_verify_src["sub_items"]:
        assert sub["text_ar"] in g_verify["text"]
    for alt in g_verify_src["approved_alternatives"]:
        assert alt["text_ar"] in g_verify["text"]


def test_lost_stolen_override_and_ls01_order_matters():
    kb = load_kb(KB_PATH)
    chunks, _ = chunk_kb(kb)
    by_id = {c["chunk_id"]: c for c in chunks}

    ov_id = "CARD_LOST_STOLEN::OVERRIDE::G-VERIFY"
    assert ov_id in by_id
    assert by_id[ov_id]["metadata"]["section_type"] == "override"
    assert "G-VERIFY" in by_id[ov_id]["text"]

    ls01 = by_id["CARD_LOST_STOLEN::LS-01"]
    assert ls01["metadata"]["order_matters"] is True


def test_categories_match_yaml_and_taxonomy():
    kb = load_kb(KB_PATH)
    chunks, _ = chunk_kb(kb)

    yaml_cats = {c["category_id"] for c in kb["categories"]}
    chunk_cats = {c["metadata"]["category_id"] for c in chunks}
    assert chunk_cats == yaml_cats | {"GLOBAL"}

    with TAXONOMY_PATH.open("r", encoding="utf-8") as f:
        taxonomy_keys = {row["kb_key"] for row in csv.DictReader(f)}
    assert yaml_cats == taxonomy_keys
    assert len(taxonomy_keys) == 14


def test_deterministic_consecutive_runs(tmp_path: Path):
    dir1 = tmp_path / "run1"
    dir2 = tmp_path / "run2"

    build_chunks(KB_PATH, dir1)
    build_chunks(KB_PATH, dir2)

    assert (dir1 / "kb_chunks.jsonl").read_bytes() == (dir2 / "kb_chunks.jsonl").read_bytes()
    assert (dir1 / "kb_excluded.jsonl").read_bytes() == (dir2 / "kb_excluded.jsonl").read_bytes()


def test_committed_chunks_match_fresh_build(tmp_path: Path):
    build_chunks(KB_PATH, tmp_path)
    assert (
        Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")
        .read_bytes()
        .replace(b"\r\n", b"\n")
        == (tmp_path / "kb_chunks.jsonl").read_bytes().replace(b"\r\n", b"\n")
    )
    assert (
        Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_excluded.jsonl")
        .read_bytes()
        .replace(b"\r\n", b"\n")
        == (tmp_path / "kb_excluded.jsonl").read_bytes().replace(b"\r\n", b"\n")
    )
