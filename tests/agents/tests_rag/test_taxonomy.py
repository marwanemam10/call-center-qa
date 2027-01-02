"""Tests for ai.SOP_Compliance_RAG_Agent.semantic_search.taxonomy."""
from __future__ import annotations

from ai.SOP_Compliance_RAG_Agent.semantic_search.taxonomy import (
    CSVTaxonomy,
    category_of,
    kb_keys_for_category,
    list_categories,
    list_subcategories,
    resolve_subcategory,
)


def test_taxonomy_loads_all_14_entries():
    tax = CSVTaxonomy()
    assert len(tax.entries()) == 14
    assert list_categories(tax) == ["Loans", "Cards", "Credit Cards", "Accounts", "ATM Issues"]
    assert len(list_subcategories("Cards", tax)) == 5


def test_resolve_subcategory_by_id_en_ar_and_alias():
    tax = CSVTaxonomy()
    assert resolve_subcategory(1, tax) == "LOAN_INSTALLMENT"
    assert resolve_subcategory("7", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("lost / stolen card", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("إيقاف كارت مسروق", tax) == "CARD_LOST_STOLEN"
    # Arabic-normalized alias ("كارت ضايع" / "ايقاف كارت مسروق")
    assert resolve_subcategory("ايقاف كارت مسروق", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("كارت ضايع", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("unknown subcategory", tax) is None


def test_kb_keys_for_category_and_category_of():
    tax = CSVTaxonomy()
    assert kb_keys_for_category("loans", tax) == [
        "LOAN_INSTALLMENT",
        "LOAN_CLEARANCE",
        "LOAN_INSTALLMENT_DUE_DATE",
        "LOAN_REQUIREMENTS",
    ]
    assert category_of("CARD_LOST_STOLEN", tax) == "Cards"
    assert category_of("NON_EXISTENT", tax) is None


def test_seed_taxonomy_ids_and_kb_keys_are_consistent():
    """seed_ticket_taxonomy.csv IDs must stay aligned with DB ticket_subcategories IDs and KB keys."""
    from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import list_kb_keys

    tax = CSVTaxonomy()
    entries = tax.entries()
    ids = [e.subcategory_id for e in entries]
    assert ids == list(range(1, len(entries) + 1))
    valid_keys = set(list_kb_keys())
    assert all(e.kb_key in valid_keys for e in entries)
