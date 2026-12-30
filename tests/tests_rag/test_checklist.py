"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.checklist."""
from __future__ import annotations

from pathlib import Path

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle, list_kb_keys
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import ChecklistItem, build_checklist, render_checklist_for_prompt
from ai.SOP_Compliance_RAG_Agent.semantic_search.statuses import ALLOWED_STATUSES, COMPLIANT_STATUS, STATUS_DEFINITIONS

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


def test_g_phone_modes_across_categories():
    # LOAN_INSTALLMENT: registered_phone_required == never
    li_by_id = {c.item_id: c for c in build_checklist(get_sop_bundle("LOAN_INSTALLMENT", KB_PATH))}
    g_phone_li = li_by_id["G-PHONE"]
    assert g_phone_li.not_applicable_for_category is True
    assert g_phone_li.note_ar == "لا ينطبق على هذه الفئة"
    assert g_phone_li.question_ar == ""
    assert g_phone_li.condition_ar is None

    # CARD_ACTIVATION: registered_phone_required == always
    ca_by_id = {c.item_id: c for c in build_checklist(get_sop_bundle("CARD_ACTIVATION", KB_PATH))}
    g_phone_ca = ca_by_id["G-PHONE"]
    assert g_phone_ca.not_applicable_for_category is False
    assert g_phone_ca.condition_ar is None
    assert g_phone_ca.mandatory is True
    assert g_phone_ca.question_ar.startswith("هل قام الموظف بـ:")

    # CARD_LOST_STOLEN: registered_phone_required == when_action
    ls_by_id = {c.item_id: c for c in build_checklist(get_sop_bundle("CARD_LOST_STOLEN", KB_PATH))}
    g_phone_ls = ls_by_id["G-PHONE"]
    assert g_phone_ls.not_applicable_for_category is False
    assert g_phone_ls.condition_ar is not None
    assert g_phone_ls.condition_ar.startswith("ينطبق فقط لو:")


def test_card_lost_stolen_override_order_and_pitfall_exception():
    bundle = get_sop_bundle("CARD_LOST_STOLEN", KB_PATH)
    checklist = build_checklist(bundle)

    by_id = {c.item_id: c for c in checklist}
    assert by_id["G-VERIFY"].override_note is not None
    assert "لا يُشترط قبل قفل الكارت" in by_id["G-VERIFY"].override_note
    assert len(by_id["G-VERIFY"].alternatives) == 5
    assert all(a.startswith("بديل معتمد: ") for a in by_id["G-VERIFY"].alternatives)

    cat_steps = [c for c in checklist if c.group == "category_step"]
    assert cat_steps[0].item_id == "LS-01"
    assert cat_steps[0].order_matters is True

    g_v02 = by_id["G-V02"]
    assert g_v02.question_ar.startswith("هل حصل إن الموظف:")
    assert any("LS-01" in n and "استثناء:" in n for n in g_v02.exception_notes)


def test_conditional_steps_sub_items_and_bank_name():
    bundle = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    checklist = build_checklist(bundle)
    by_id = {c.item_id: c for c in checklist}

    li02 = by_id["LI-02"]
    assert li02.applies_when is not None
    assert li02.condition_ar == f"ينطبق فقط لو: {li02.applies_when}"
    assert not li02.question_ar.startswith("(ينطبق فقط لو:")

    g_greet = by_id["G-GREET"]
    assert len(g_greet.sub_items) == 3
    assert all(s.startswith("بند فرعي: ") for s in g_greet.sub_items)
    assert f"({bundle.bank_ar})" in g_greet.sub_items[0]


def test_checklist_deterministic():
    b1 = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    b2 = get_sop_bundle("LOAN_INSTALLMENT", KB_PATH)
    assert build_checklist(b1) == build_checklist(b2)


def test_render_checklist_for_prompt_contains_all_items():
    for key in list_kb_keys(KB_PATH):
        bundle = get_sop_bundle(key, KB_PATH)
        checklist = build_checklist(bundle)
        rendered = render_checklist_for_prompt(checklist, bundle=bundle)
        for code in STATUS_DEFINITIONS:
            assert code in rendered
        for item in checklist:
            assert item.item_id in rendered
            assert item.allowed_statuses == ALLOWED_STATUSES[item.answer_type]
            assert item.compliant_status == COMPLIANT_STATUS[item.answer_type]
            if item.question_ar:
                assert item.question_ar in rendered
            if item.not_applicable_for_category:
                assert "لا ينطبق على هذه الفئة" in rendered
                assert item.fixed_status == "not_applicable"
            else:
                assert ", ".join(item.allowed_statuses) in rendered
                assert f"الإجابة السليمة: {item.compliant_status}" in rendered


def test_checklist_answer_types():
    for key in list_kb_keys(KB_PATH):
        checklist = build_checklist(get_sop_bundle(key, KB_PATH))
        for item in checklist:
            assert item.answer_type in ALLOWED_STATUSES
            assert item.allowed_statuses == ALLOWED_STATUSES[item.answer_type]
            assert item.compliant_status == COMPLIANT_STATUS[item.answer_type]
            if key == "LOAN_INSTALLMENT" and item.item_id == "G-PHONE":
                assert item.answer_type == "step"
                assert item.fixed_status == "not_applicable"


def test_prompt_contains_answer_vocab():
    for key in list_kb_keys(KB_PATH):
        bundle = get_sop_bundle(key, KB_PATH)
        checklist = build_checklist(bundle)
        rendered = render_checklist_for_prompt(checklist, bundle=bundle)
        assert "تعريف حالات التقييم" in rendered
        for code in STATUS_DEFINITIONS:
            assert code in rendered
        for item in checklist:
            if not item.not_applicable_for_category:
                assert f"الإجابات المسموحة: {', '.join(item.allowed_statuses)}" in rendered
                assert f"الإجابة السليمة: {item.compliant_status}" in rendered
