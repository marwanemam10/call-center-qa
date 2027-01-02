"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline (required ticket contract, JudgedTranscript, conflict_top_k)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai.SOP_Compliance_RAG_Agent.semantic_search.config import RAGConfig
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import KBIndex, build_index
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput, prepare_agent_input
from test_index import FakeEmbedder

CALL_1_PATH = Path("ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.json")
CHUNKS_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")


def _make_index(tmp_path: Path, **cfg_kwargs) -> tuple[KBIndex, RAGConfig]:
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    return KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder), RAGConfig(
        index_dir=idx_dir, **cfg_kwargs
    )


def test_resolution_order_explicit_args(tmp_path: Path):
    index, cfg = _make_index(tmp_path)

    # 1. Consistent kb_key and subcategory_id
    res1 = prepare_agent_input(
        CALL_1_PATH,
        category="Loans",
        kb_key="LOAN_INSTALLMENT",
        subcategory_id=4,
        index=index,
        config=cfg,
    )
    assert isinstance(res1, AgentInput)
    assert res1.kb_key == "LOAN_INSTALLMENT"
    assert res1.category_source == "ticket_kb_key"

    # 2. Explicit subcategory_id (call-1.ticket.json also resolves to LOAN_INSTALLMENT)
    res2 = prepare_agent_input(
        CALL_1_PATH, category="Loans", subcategory_id=4, index=index, config=cfg
    )
    assert res2.kb_key == "LOAN_INSTALLMENT"
    assert res2.category_source == "ticket_subcategory"

    # 3. Category by numeric category_id
    res_cat_id = prepare_agent_input(
        CALL_1_PATH, category=1, subcategory_id=4, index=index, config=cfg
    )
    assert res_cat_id.kb_key == "LOAN_INSTALLMENT"

    # 3. Explicit subcategory name (Arabic/alias)
    res3 = prepare_agent_input(
        CALL_1_PATH, category="Loans", subcategory="قسط القرض", index=index, config=cfg
    )
    assert res3.kb_key == "LOAN_INSTALLMENT"
    assert res3.category_source == "ticket_subcategory"


def test_resolution_from_sibling_ticket_json(tmp_path: Path):
    index, cfg = _make_index(tmp_path)

    call_copy = tmp_path / "sample.json"
    call_copy.write_text(CALL_1_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    ticket_copy = tmp_path / "sample.ticket.json"
    ticket_copy.write_text(
        json.dumps({"category": "Loans", "subcategory_id": 4}), encoding="utf-8"
    )

    res = prepare_agent_input(call_copy, index=index, config=cfg)
    assert res.kb_key == "LOAN_INSTALLMENT"
    assert res.category_source == "ticket_subcategory"


def test_missing_or_invalid_ticket_raises_value_error(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    # Isolate from call-1.ticket.json by copying call-1.json alone
    bare_call = tmp_path / "bare.json"
    bare_call.write_text(CALL_1_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    # Missing category -> ValueError
    with pytest.raises(ValueError, match="category"):
        prepare_agent_input(bare_call, index=index, config=cfg)

    # Category without subcategory/kb_key -> ValueError
    with pytest.raises(ValueError, match="subcategory"):
        prepare_agent_input(bare_call, category="Loans", index=index, config=cfg)

    # Unknown category -> ValueError
    with pytest.raises(ValueError, match="Unknown ticket category"):
        prepare_agent_input(
            bare_call, category="NoSuchCat", subcategory="Loan Installment", index=index, config=cfg
        )

    # Unknown subcategory -> ValueError
    with pytest.raises(ValueError, match="Unknown subcategory"):
        prepare_agent_input(
            bare_call, category="Loans", subcategory="UnknownSub", index=index, config=cfg
        )

    # Unknown subcategory_id -> ValueError
    with pytest.raises(ValueError, match="Unknown subcategory_id"):
        prepare_agent_input(
            bare_call, category="Loans", subcategory_id=999, index=index, config=cfg
        )

    # Subcategory not belonging to given category -> ValueError
    with pytest.raises(ValueError, match="does not belong to category"):
        prepare_agent_input(
            bare_call, category="Loans", subcategory_id=7, index=index, config=cfg
        )


def test_judged_transcript_load_and_asr_needs_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    judged = {
        "audio_id": "aud-42",
        "agent_id": "emp-9",
        "duration": 100.0,
        "language": "ar",
        "raw_text": "raw",
        "speaker_map": {"speaker_0": "agent", "speaker_1": "customer"},
        "segments": [
            {"start": 0.0, "end": 5.0, "speaker": "agent", "text": "مساء الخير بنك رقيب مرام مع حضرتك"},
            {"start": 5.0, "end": 12.0, "speaker": "customer", "text": "عايز اسدد قسط القرض"},
            {"start": 12.0, "end": 15.0, "speaker": "unknown", "text": "تشويش غير واضح"},
        ],
        "corrections": [{"from": "مرام", "to": "مريم", "reason": "already applied"}],
        "needs_review": True,
        "review_reasons": ["low_confidence"],
        "judge_applied": True,
        "timings": {},
    }

    res = prepare_agent_input(
        judged, category="Loans", subcategory="Loan Installment", index=index, config=cfg
    )
    assert res.call.call_id == "aud-42"
    assert res.call.employee_id == "emp-9"
    assert res.call.role_source == "from_diarization"
    assert [t.role for t in res.call.turns] == ["employee", "customer", "unknown"]
    # judge_applied=True -> corrections must NOT be re-applied
    assert "مرام" in res.call.turns[0].text
    assert "مريم" not in res.call.turns[0].text
    # Unknown turn excluded from employee evidence & fact matching
    for ev in res.evidence_candidates:
        assert all(m.turn_index != 2 for m in ev.matches)
    assert all(tf.turn_index != 2 for tf in res.fact_matches)
    # Informational skipped mixed-speaker check warning + unknown warning present
    assert any("متحدث غير معروف" in w for w in res.warnings)
    # ASR needs_review=True propagates
    assert res.needs_review is True


def test_conflict_top_k_and_informational_warnings(tmp_path: Path):
    # Informational warning (skipped mixed-speaker check because no words) must NOT set needs_review
    judged_clean = {
        "audio_id": "aud-clean",
        "agent_id": "emp-1",
        "duration": 20.0,
        "segments": [
            {"start": 0.0, "end": 5.0, "speaker": "agent", "text": "مساء الخير بنك رقيب"},
            {"start": 5.0, "end": 15.0, "speaker": "customer", "text": "عايز اسدد قسط القرض"},
        ],
        "needs_review": False,
        "judge_applied": True,
    }
    # Use conflict_top_k=14 so ticket is guaranteed inside top-k -> no review
    index, cfg_wide = _make_index(tmp_path, conflict_top_k=14)
    res_inside = prepare_agent_input(
        judged_clean, category="Loans", subcategory="Loan Installment", index=index, config=cfg_wide
    )
    assert res_inside.category_check is not None
    assert res_inside.category_check.startswith("matches the ticket")
    assert res_inside.needs_review is False
    assert res_inside.review_reasons == []
    assert not any("تم تخطي فحص تداخل المتحدثين" in w for w in res_inside.warnings)

    # Conflict outside top-k -> category_check differs + needs_review=True
    cfg_strict = RAGConfig(index_dir=cfg_wide.index_dir, conflict_top_k=1)
    top1_key = res_inside.category_guesses.all_turns[0].kb_key
    other_cat, other_sub = (
        ("Cards", "Card Activation") if top1_key != "CARD_ACTIVATION" else ("Loans", "Loan Clearance")
    )
    res_outside = prepare_agent_input(
        judged_clean, category=other_cat, subcategory=other_sub, index=index, config=cfg_strict
    )
    assert res_outside.category_check is not None
    assert res_outside.category_check.startswith("differs from the ticket")
    assert res_outside.needs_review is True


def test_unknown_speaker_over_20_percent_sets_needs_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path, conflict_top_k=14)
    judged_high_unk = {
        "audio_id": "aud-unk",
        "agent_id": "emp-1",
        "duration": 10.0,
        "segments": [
            {"start": 0.0, "end": 4.0, "speaker": "agent", "text": "مساء الخير"},
            {"start": 4.0, "end": 7.0, "speaker": "customer", "text": "قسط القرض"},
            {"start": 7.0, "end": 10.0, "speaker": "unknown", "text": "كلام غير واضح"},  # 30%
        ],
        "needs_review": False,
        "judge_applied": True,
    }
    res = prepare_agent_input(
        judged_high_unk, category="Loans", subcategory="Loan Installment", index=index, config=cfg
    )
    assert res.call.unknown_speaker_ratio > 0.20
    assert res.needs_review is True
    assert any("20%" in r for r in res.review_reasons)


def test_conflicting_ticket_fields_raises_value_error(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    bare_call = tmp_path / "bare.json"
    bare_call.write_text(CALL_1_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(ValueError, match="LOAN_INSTALLMENT") as exc_info:
        prepare_agent_input(
            bare_call,
            category="Loans",
            kb_key="LOAN_INSTALLMENT",
            subcategory_id=2,
            index=index,
            config=cfg,
        )
    assert "2" in str(exc_info.value)

    with pytest.raises(ValueError, match="Loan Clearance") as exc_info2:
        prepare_agent_input(
            bare_call,
            category="Loans",
            subcategory_id=2,
            subcategory="Loan Clearance",
            index=index,
            config=cfg,
        )
    assert "2" in str(exc_info2.value)


def test_all_unknown_speakers_sets_no_employee_turns(tmp_path: Path):
    index, cfg = _make_index(tmp_path, conflict_top_k=14)
    all_unk = {
        "audio_id": "aud-all-unk",
        "agent_id": "emp-1",
        "duration": 10.0,
        "segments": [
            {"start": 0.0, "end": 5.0, "speaker": "unknown", "text": "مساء الخير بنك رقيب"},
            {"start": 5.0, "end": 10.0, "speaker": "unknown", "text": "قسط القرض"},
        ],
        "needs_review": False,
        "judge_applied": True,
    }
    res = prepare_agent_input(
        all_unk, category="Loans", subcategory_id=4, index=index, config=cfg
    )
    assert all(t.role == "unknown" for t in res.call.turns)
    assert res.needs_review is True
    assert "no employee turns identified" in res.review_reasons
    assert all(not ev.matches for ev in res.evidence_candidates)
    assert res.fact_matches == []
