"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline (resolution order, mismatch, unknown names, AgentInput)."""
from __future__ import annotations

import json
from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.config import RAGConfig
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import KBIndex, build_index
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput, prepare_agent_input
from test_index import FakeEmbedder

CALL_1_PATH = Path("ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.json")
CHUNKS_PATH = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")


def _make_index(tmp_path: Path) -> tuple[KBIndex, RAGConfig]:
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=CHUNKS_PATH, out_dir=idx_dir, embedder=embedder)
    return KBIndex.load(idx_dir, chunks_path=CHUNKS_PATH, embedder=embedder), RAGConfig(index_dir=idx_dir)


def test_resolution_order_explicit_args(tmp_path: Path):
    index, cfg = _make_index(tmp_path)

    # 1. Explicit kb_key wins over everything
    res1 = prepare_agent_input(
        CALL_1_PATH, kb_key="LOAN_INSTALLMENT", subcategory_id=7, index=index, config=cfg
    )
    assert isinstance(res1, AgentInput)
    assert res1.kb_key == "LOAN_INSTALLMENT"
    assert res1.category_source == "ticket_kb_key"
    assert res1.needs_review is False

    # 2. Explicit subcategory_id
    res2 = prepare_agent_input(CALL_1_PATH, subcategory_id=1, index=index, config=cfg)
    assert res2.kb_key == "LOAN_INSTALLMENT"
    assert res2.category_source == "ticket_subcategory"
    assert res2.needs_review is False

    # 3. Explicit subcategory name (Arabic/alias)
    res3 = prepare_agent_input(CALL_1_PATH, subcategory="قسط القرض", index=index, config=cfg)
    assert res3.kb_key == "LOAN_INSTALLMENT"
    assert res3.category_source == "ticket_subcategory"
    assert res3.needs_review is False


def test_resolution_order_from_ticket_json_and_category_guess(tmp_path: Path):
    index, cfg = _make_index(tmp_path)

    call_copy = tmp_path / "sample.json"
    call_copy.write_text(CALL_1_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    ticket_copy = tmp_path / "sample.ticket.json"
    ticket_copy.write_text(json.dumps({"subcategory_id": 1}), encoding="utf-8")

    # 4. Sibling <stem>.ticket.json
    res4 = prepare_agent_input(call_copy, index=index, config=cfg)
    assert res4.kb_key == "LOAN_INSTALLMENT"
    assert res4.category_source == "ticket_subcategory"
    assert res4.needs_review is False

    # 5. Category only -> guessed_within_category + needs_review=True
    res5 = prepare_agent_input(CALL_1_PATH, category="Loans", index=index, config=cfg)
    assert res5.kb_key in {
        "LOAN_INSTALLMENT",
        "LOAN_CLEARANCE",
        "LOAN_INSTALLMENT_DUE_DATE",
        "LOAN_REQUIREMENTS",
    }
    assert res5.category_source == "guessed_within_category"
    assert res5.needs_review is True

    # 6. Full guess -> guessed + needs_review=True
    res6 = prepare_agent_input(CALL_1_PATH, index=index, config=cfg)
    assert res6.category_source == "guessed"
    assert res6.needs_review is True
    assert res6.category_check is None


def test_mismatch_and_unknown_names_set_needs_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path)

    # Mismatch: subcategory 7 (CARD_LOST_STOLEN, Cards) vs category="Loans" -> keeps CARD_LOST_STOLEN + warns
    res_mismatch = prepare_agent_input(
        CALL_1_PATH, category="Loans", subcategory_id=7, index=index, config=cfg
    )
    assert res_mismatch.kb_key == "CARD_LOST_STOLEN"
    assert res_mismatch.needs_review is True
    assert any("تعارض" in w for w in res_mismatch.warnings)

    # Unknown category & unknown subcategory -> warns + needs_review=True
    res_unknown = prepare_agent_input(
        CALL_1_PATH, category="NoSuchCat", subcategory="NoSuchSub", index=index, config=cfg
    )
    assert res_unknown.needs_review is True
    assert len(res_unknown.warnings) >= 2


def test_category_subcategory_mismatch_flags_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    res = prepare_agent_input(
        CALL_1_PATH, category="Loans", subcategory_id=7, index=index, config=cfg
    )
    assert res.kb_key == "CARD_LOST_STOLEN"
    assert res.category_source == "ticket_subcategory"
    assert res.needs_review is True
    assert any("تعارض" in w for w in res.warnings)


def test_unknown_category_or_subcategory_flags_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    res_sub = prepare_agent_input(
        CALL_1_PATH, subcategory="UnknownSub", index=index, config=cfg
    )
    assert res_sub.needs_review is True
    assert res_sub.category_source == "guessed"
    assert any("UnknownSub" in w for w in res_sub.warnings)

    res_both = prepare_agent_input(
        CALL_1_PATH, category="UnknownCat", subcategory_id=999, index=index, config=cfg
    )
    assert res_both.needs_review is True
    assert res_both.category_source == "guessed"
    assert len(res_both.warnings) >= 2


def test_guessed_sources_set_needs_review(tmp_path: Path):
    index, cfg = _make_index(tmp_path)
    res_full = prepare_agent_input(CALL_1_PATH, index=index, config=cfg)
    assert res_full.category_source == "guessed"
    assert res_full.needs_review is True

    res_within = prepare_agent_input(CALL_1_PATH, category="Loans", index=index, config=cfg)
    assert res_within.category_source == "guessed_within_category"
    assert res_within.needs_review is True
