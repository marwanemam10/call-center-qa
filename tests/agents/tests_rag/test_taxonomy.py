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
    assert len(list_subcategories(2, tax)) == 5


def test_resolve_subcategory_by_id_en_ar_and_alias():
    tax = CSVTaxonomy()
    assert resolve_subcategory(4, tax) == "LOAN_INSTALLMENT"
    assert resolve_subcategory("7", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("lost / stolen card", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("إيقاف كارت مسروق", tax) == "CARD_LOST_STOLEN"
    # Arabic-normalized alias ("كارت ضايع" / "ايقاف كارت مسروق")
    assert resolve_subcategory("ايقاف كارت مسروق", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("كارت ضايع", tax) == "CARD_LOST_STOLEN"
    assert resolve_subcategory("unknown subcategory", tax) is None


def test_kb_keys_for_category_and_category_of():
    tax = CSVTaxonomy()
    expected_loans = [
        "LOAN_REQUIREMENTS",
        "LOAN_INSTALLMENT_DUE_DATE",
        "LOAN_CLEARANCE",
        "LOAN_INSTALLMENT",
    ]
    assert kb_keys_for_category("loans", tax) == expected_loans
    assert kb_keys_for_category(1, tax) == expected_loans
    assert kb_keys_for_category("1", tax) == expected_loans
    assert category_of("CARD_LOST_STOLEN", tax) == "Cards"
    assert category_of("NON_EXISTENT", tax) is None


def test_seed_taxonomy_matches_db_ids_and_categories():
    """seed_ticket_taxonomy.csv IDs must match exact DB ticket_subcategories & ticket_categories."""
    from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import list_kb_keys

    expected_rows = [
        (1, 1, "Loans", "LOAN_REQUIREMENTS"),
        (2, 1, "Loans", "LOAN_INSTALLMENT_DUE_DATE"),
        (3, 1, "Loans", "LOAN_CLEARANCE"),
        (4, 1, "Loans", "LOAN_INSTALLMENT"),
        (5, 2, "Cards", "CARD_PIN_ATTEMPTS"),
        (6, 2, "Cards", "ATM_WITHDRAWAL"),
        (7, 2, "Cards", "CARD_LOST_STOLEN"),
        (8, 2, "Cards", "CARD_ISSUANCE"),
        (9, 2, "Cards", "CARD_ACTIVATION"),
        (10, 3, "Credit Cards", "CC_PAYMENT_DUE_DATE"),
        (11, 3, "Credit Cards", "CC_OUTSTANDING_BALANCE"),
        (12, 4, "Accounts", "ACCOUNT_OPENING"),
        (13, 5, "ATM Issues", "ATM_DEPOSIT_NOT_REFLECTED"),
        (14, 5, "ATM Issues", "ATM_CASH_NOT_DISPENSED"),
    ]

    tax = CSVTaxonomy()
    entries = tax.entries()
    actual = [(e.subcategory_id, e.category_id, e.category_name, e.kb_key) for e in entries]
    assert actual == expected_rows

    valid_keys = set(list_kb_keys())
    for sid, cid, cname, kb_key in expected_rows:
        assert kb_key in valid_keys
        assert resolve_subcategory(sid, tax) == kb_key
        assert category_of(kb_key, tax) == cname
        assert kb_key in kb_keys_for_category(cid, tax)
