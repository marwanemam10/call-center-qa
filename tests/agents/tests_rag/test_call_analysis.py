"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis (using FakeEmbedder, zero network calls)."""
from __future__ import annotations

import json
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle
from ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis import (
    EVIDENCE_DISCLAIMER,
    compare_with_expected,
    guess_category,
    load_call,
    make_word_windows,
    match_evidence,
    match_facts,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import build_checklist
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import KBIndex, build_index
from test_index import FakeEmbedder

CALL_1_PATH = Path("ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.json")
CHUNKS_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")
KB_PATH = Path("ai/kb/raqeeb_kb.yaml")


def test_load_call_1_roles_and_corrections():
    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    assert call.employee_speaker == "speaker_0"
    assert call.role_source == "bank_name_rule"
    assert call.category_source == "guessed"
    assert call.provided_kb_key is None
    assert "بنك رقيب" in call.role_rule
    assert call.warnings == []

    cust_turns = [t for t in call.turns if t.role == "customer"]
    assert any("أودع بنفسي" in t.text for t in cust_turns)
    assert not any("اوجع بنفسي" in t.text for t in cust_turns)


def test_explicit_roles_and_provided_category():
    data = {
        "kb_key": "CARD_LOST_STOLEN",
        "diarized_segments": [
            {"speaker": "Customer", "start": 0.0, "end": 2.0, "text": "محفظتي اتسرقت"},
            {"speaker": "Agent", "start": 2.5, "end": 5.0, "text": "هقفل الكارت فوراً"},
        ],
    }
    call = load_call(data, kb_path=KB_PATH)
    assert call.employee_speaker == "Agent"
    assert call.role_source == "from_diarization"
    assert call.provided_kb_key == "CARD_LOST_STOLEN"
    assert call.category_source == "from_ticket"
    assert call.turns[0].role == "customer"
    assert call.turns[1].role == "employee"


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


def test_word_windows_and_long_turn_two_facts(tmp_path: Path):
    windows = make_word_windows(" ".join(f"w{i}" for i in range(15)), window=12, stride=6)
    assert len(windows) == 2

    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    # Long turn combining LI-F03 (late fee 2% min 30 EGP) and LD-F04 (no grace period)
    long_call = load_call(
        {
            "diarized_segments": [
                {
                    "speaker": "speaker_0",
                    "start": 82.38,
                    "end": 91.42,
                    "text": (
                        "غرامة التأخير 2% من قيمة القسط المتأخر بحد أدنى 30 جنيه "
                        "وكمان لا توجد فترة سماح والغرامة تبدأ فور الاستحقاق لو الرصيد لا يغطي القسط"
                    ),
                }
            ]
        },
        kb_path=KB_PATH,
    )
    tf = match_facts(long_call, index, selected_kb_key="LOAN_INSTALLMENT", top_n=5, window=12, stride=6)
    matched_ids = {m.item_id for m in tf[0].matches}
    assert "LI-F03" in matched_ids
    assert "LD-F04" in matched_ids


def test_match_evidence_only_employee_turns():
    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    checklist = build_checklist(get_sop_bundle("LOAN_INSTALLMENT", KB_PATH))
    embedder = FakeEmbedder()

    evidences = match_evidence(checklist, call, embedder, top_n=2)
    emp_indices = {t.turn_index for t in call.turns if t.role == "employee"}

    assert len(evidences) > 0
    ev_by_id = {ev.item_id: ev for ev in evidences}
    assert len(ev_by_id["G-VERIFY"].sub_item_matches) == 3
    assert len(ev_by_id["G-VERIFY"].evidence_union) >= len(ev_by_id["G-VERIFY"].matches)
    assert [m.start for m in ev_by_id["G-VERIFY"].evidence_union] == sorted(
        m.start for m in ev_by_id["G-VERIFY"].evidence_union
    )

    for ev in evidences:
        assert ev.disclaimer == EVIDENCE_DISCLAIMER
        for m in ev.matches:
            assert m.turn_index in emp_indices
            assert m.speaker == call.employee_speaker
            assert m.matched_window


def test_guess_category_and_compare_expected(tmp_path: Path):
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    index = KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder)

    call = load_call(CALL_1_PATH, kb_path=KB_PATH)
    guesses = guess_category(call, index, k=3)
    assert len(guesses.first_two_turns) == 3
    assert all(g.kb_key != "GLOBAL" for g in guesses.first_two_turns)

    turn_facts = match_facts(call, index, selected_kb_key="LOAN_INSTALLMENT", top_n=5)
    with Path("ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.expected.json").open("r", encoding="utf-8") as f:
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
