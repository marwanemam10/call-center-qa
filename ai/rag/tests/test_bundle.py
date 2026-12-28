"""Tests for ai.rag.bundle."""
from __future__ import annotations

from pathlib import Path

import pytest

from ai.rag.bundle import (
    SOPBundle,
    UnknownCategoryError,
    get_sop_bundle,
    list_kb_keys,
    render_for_prompt,
)
from ai.rag.chunker import load_kb

KB_PATH = Path("ai/kb/raqeeb_kb.yaml")


def test_every_kb_key_returns_bundle():
    keys = list_kb_keys(KB_PATH)
    assert len(keys) == 14
    for key in keys:
        bundle = get_sop_bundle(key, KB_PATH)
        assert isinstance(bundle, SOPBundle)
        assert bundle.kb_key == key


def test_unknown_category_raises():
    with pytest.raises(UnknownCategoryError):
        get_sop_bundle("NON_EXISTENT_CATEGORY", KB_PATH)


def test_no_non_verified_item_in_any_bundle():
    kb = load_kb(KB_PATH)
    non_verified = set()
    for item in kb["global_steps"] + kb.get("global_pitfalls", []):
        if item["status"] != "verified":
            non_verified.add(item["id"])
    for cat in kb["categories"]:
        for item in cat.get("required_steps", []) + cat.get("facts", []) + cat.get("pitfalls", []):
            if item["status"] != "verified":
                non_verified.add(item["id"])

    assert non_verified == {"DN-F04"}

    for key in list_kb_keys(KB_PATH):
        bundle = get_sop_bundle(key, KB_PATH)
        all_items = bundle.global_steps + bundle.category_steps + bundle.facts + bundle.pitfalls
        ids = {item["id"] for item in all_items}
        assert ids.isdisjoint(non_verified)
        if key == "ATM_DEPOSIT_NOT_REFLECTED":
            assert "DN-F04" in bundle.excluded_ids


def test_card_lost_stolen_override_and_render():
    bundle = get_sop_bundle("CARD_LOST_STOLEN", KB_PATH)
    assert len(bundle.overrides) == 1
    assert bundle.overrides[0]["global_step"] == "G-VERIFY"

    # Category steps ordered with LS-01 (order 1), LS-02 (order 2) first
    assert [s["id"] for s in bundle.category_steps[:2]] == ["LS-01", "LS-02"]

    rendered = render_for_prompt(bundle)
    # Override includes both id and the name/text of G-VERIFY
    assert "G-VERIFY" in rendered
    assert "التحقق من هوية العميل بالبيانات الأساسية الثلاثة" in rendered
    assert "لا يُشترط قبل قفل الكارت" in rendered

    # Every item id appears in render
    for item in bundle.global_steps + bundle.category_steps + bundle.facts + bundle.pitfalls:
        assert item["id"] in rendered

    # Grading/routing metadata fields appear in render
    assert "تلميح الكشف:" in rendered
    assert "يجب أن يسبق:" in rendered
    assert "الترتيب مهم: نعم" in rendered
    assert "شرط التطبيق:" in rendered
    assert "مصدر الدليل:" in rendered
    assert "الموضع: last" in rendered
    assert "أي ترتيب مقبول" in rendered


def test_render_deterministic_across_runs():
    b1 = get_sop_bundle("CARD_LOST_STOLEN", KB_PATH)
    b2 = get_sop_bundle("CARD_LOST_STOLEN", KB_PATH)
    assert render_for_prompt(b1) == render_for_prompt(b2)
