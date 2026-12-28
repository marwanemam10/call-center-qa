"""Tests for ai.rag.call_analysis (using FakeEmbedder, zero network calls)."""
from __future__ import annotations

import json
from pathlib import Path

from ai.rag.bundle import get_sop_bundle
from ai.rag.call_analysis import (
    EVIDENCE_DISCLAIMER,
    compare_with_expected,
    guess_category,
    load_call,
    match_evidence,
    match_facts,
)
from ai.rag.checklist import build_checklist
from ai.rag.index import KBIndex, build_index
from ai.rag.tests.test_index import FakeEmbedder

CALL_1_PATH = Path("ai/demo/samples/call-1.json")
CHUNKS_PATH = Path("ai/rag/data/kb_chunks.jsonl")
KB_PATH = Path("ai/kb/raqeeb_kb.yaml")


def test_load_call_1_roles_and_corrections():
    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    assert call.employee_speaker == "speaker_0"
    assert "بنك رقيب" in call.role_rule
    assert call.warnings == []

    # Correction applied: "اوجع بنفسي؟" -> "أودع بنفسي؟"
    cust_turns = [t for t in call.turns if t.role == "customer"]
    assert any("أودع بنفسي" in t.text for t in cust_turns)
    assert not any("اوجع بنفسي" in t.text for t in cust_turns)


def test_mixed_speaker_validator_flags_broken_segment():
    broken = {
        "needs_review": True,
        "review_reasons": ["overlap"],
        "words": [
            {"word": "أهلاً", "start": 1.0, "end": 1.4, "speaker": "speaker_0"},
            {"word": "أيوة", "start": 1.5, "end": 1.9, "speaker": "speaker_1"},
        ],
        "diarized_segments": [
            {"speaker": "speaker_0", "start": 1.0, "end": 2.0, "text": "أهلاً أيوة"}
        ],
        "corrections": [],
    }
    call = load_call(broken, kb_path=KB_PATH)
    assert any("needs_review" in w for w in call.warnings)
    assert any("المقطع #1" in w for w in call.warnings)


def test_match_evidence_only_employee_turns():
    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    checklist = build_checklist(get_sop_bundle("LOAN_INSTALLMENT", KB_PATH))
    embedder = FakeEmbedder()

    evidences = match_evidence(checklist, call, embedder, top_n=2)
    emp_indices = {t.turn_index for t in call.turns if t.role == "employee"}

    assert len(evidences) > 0
    for ev in evidences:
        assert ev.disclaimer == EVIDENCE_DISCLAIMER
        for m in ev.matches:
            assert m.turn_index in emp_indices
            assert m.speaker == call.employee_speaker


def test_guess_category_and_match_facts(tmp_path: Path):
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    guesses = guess_category(call, index, k=3)
    assert len(guesses.first_two_turns) == 3
    assert all(g.kb_key != "GLOBAL" for g in guesses.first_two_turns)

    turn_facts = match_facts(call, index, selected_kb_key="LOAN_INSTALLMENT", top_n=3)
    assert len(turn_facts) == len([t for t in call.turns if t.role == "employee"])
    assert any(
        m.cross_category for tf in turn_facts for m in tf.matches
    )

    with Path("ai/demo/samples/call-1.expected.json").open("r", encoding="utf-8") as f:
        expected_data = json.load(f)
    checklist = build_checklist(get_sop_bundle("LOAN_INSTALLMENT", KB_PATH))
    evidences = match_evidence(checklist, call, embedder, top_n=2)
    summary = compare_with_expected(expected_data, checklist, evidences, turn_facts)

    assert summary.total_with_evidence == 8
    by_id = {c.item_id: c for c in summary.comparisons}
    assert by_id["G-PHONE"].status_icon == "➖"
    assert by_id["LI-01"].status_icon == "➖"
    assert by_id["G-V01"].status_icon == "➖"
    assert by_id["LD-F04"].is_cross_category is True
