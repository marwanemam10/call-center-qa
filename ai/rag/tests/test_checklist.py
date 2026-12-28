"""Tests for ai.rag.checklist."""
from __future__ import annotations

from pathlib import Path

from ai.rag.bundle import get_sop_bundle, list_kb_keys
from ai.rag.checklist import ChecklistItem, build_checklist

KB_PATH = Path("ai/kb/raqeeb_kb.yaml")


def test_every_verified_item_appears_once_and_no_non_verified():
    for key in list_kb_keys(KB_PATH):
        bundle = get_sop_bundle(key, KB_PATH)
        checklist = build_checklist(bundle)

        expected_items = (
            bundle.global_steps + bundle.category_steps + bundle.facts + bundle.pitfalls
        )
        expected_ids = [item["id"] for item in expected_items]
        actual_ids = [c.item_id for c in checklist]

        assert actual_ids == expected_ids
        assert len(actual_ids) == len(set(actual_ids))
        assert "DN-F04" not in actual_ids
        assert all(isinstance(c, ChecklistItem) for c in checklist)


def test_card_lost_stolen_override_and_order():
    bundle = get_sop_bundle("CARD_LOST_STOLEN", KB_PATH)
    checklist = build_checklist(bundle)

    by_id = {c.item_id: c for c in checklist}
    assert by_id["G-VERIFY"].override_note is not None
    assert "لا يُشترط قبل قفل الكارت" in by_id["G-VERIFY"].override_note

    cat_steps = [c for c in checklist if c.group == "category_step"]
    assert cat_steps[0].item_id == "LS-01"
    assert cat_steps[0].order_matters is True


def test_conditional_steps_and_sub_items_format():
    bundle = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    checklist = build_checklist(bundle)
    by_id = {c.item_id: c for c in checklist}

    li02 = by_id["LI-02"]
    assert li02.applies_when is not None
    assert f"(ينطبق فقط لو: {li02.applies_when})" in li02.question_ar

    g_greet = by_id["G-GREET"]
    assert len(g_greet.sub_items) == 3
    assert all(s.startswith("بند فرعي: ") for s in g_greet.sub_items)


def test_checklist_deterministic():
    b1 = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    b2 = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    assert build_checklist(b1) == build_checklist(b2)
