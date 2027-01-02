"""Ticket taxonomy lookup (CSV-backed behind a small interface for future DB swap)."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

from ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis import normalize_arabic
from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import load_kb

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TAXONOMY_PATH = _REPO_ROOT / "ai" / "kb" / "seed_ticket_taxonomy.csv"
DEFAULT_KB_PATH = _REPO_ROOT / "ai" / "kb" / "raqeeb_kb.yaml"


class TaxonomyEntry(BaseModel):
    """Single subcategory mapping entry."""

    subcategory_id: int
    category_id: int | None = None
    category_name: str
    subcategory_name: str
    subcategory_name_ar: str
    kb_key: str
    aliases: list[str] = Field(default_factory=list)


class TaxonomyStore(Protocol):
    """Interface so CSVTaxonomy can later be replaced by a DB-backed store.

    IMPORTANT: ``seed_ticket_taxonomy.csv`` ``subcategory_id`` values must equal
    the DB ``ticket_subcategories`` IDs.
    TODO(db-taxonomy): When DB access is available from this package, implement a
    DB-backed ``TaxonomyStore`` that reads ``ticket_subcategories`` (preferring
    its ``kb_key`` column if present) instead of ``seed_ticket_taxonomy.csv``.
    """

    def entries(self) -> list[TaxonomyEntry]:
        """Return all taxonomy entries."""


class CSVTaxonomy:
    """Loads seed_ticket_taxonomy.csv + KB aliases from raqeeb_kb.yaml."""

    def __init__(
        self,
        csv_path: Path = DEFAULT_TAXONOMY_PATH,
        kb_path: Path = DEFAULT_KB_PATH,
    ) -> None:
        aliases_by_key: dict[str, list[str]] = {}
        if kb_path.exists():
            kb = load_kb(kb_path)
            for cat in kb.get("categories", []):
                aliases_by_key[str(cat["category_id"])] = [
                    str(a) for a in cat.get("aliases", [])
                ]

        rows: list[TaxonomyEntry] = []
        with csv_path.open("r", encoding="utf-8") as f:
            for idx, row in enumerate(csv.DictReader(f), start=1):
                sid = int(row["subcategory_id"]) if row.get("subcategory_id") else idx
                cid = int(row["category_id"]) if row.get("category_id") else None
                kb_key = str(row["kb_key"]).strip()
                rows.append(
                    TaxonomyEntry(
                        subcategory_id=sid,
                        category_id=cid,
                        category_name=str(row["category_name"]).strip(),
                        subcategory_name=str(row["subcategory_name"]).strip(),
                        subcategory_name_ar=str(row["subcategory_name_ar"]).strip(),
                        kb_key=kb_key,
                        aliases=aliases_by_key.get(kb_key, []),
                    )
                )
        self._entries = rows

    def entries(self) -> list[TaxonomyEntry]:
        return list(self._entries)


def _get_store(taxonomy: TaxonomyStore | None = None) -> TaxonomyStore:
    return taxonomy if taxonomy is not None else CSVTaxonomy()


def _norm(text: str) -> str:
    return normalize_arabic(text).casefold()


def list_categories(taxonomy: TaxonomyStore | None = None) -> list[str]:
    """Return unique ticket category names in taxonomy order."""
    seen: list[str] = []
    for e in _get_store(taxonomy).entries():
        if e.category_name not in seen:
            seen.append(e.category_name)
    return seen


def list_subcategories(
    category_name: int | str | None = None,
    taxonomy: TaxonomyStore | None = None,
) -> list[TaxonomyEntry]:
    """Return taxonomy entries, optionally filtered by category_id or category_name."""
    entries = _get_store(taxonomy).entries()
    if category_name is None:
        return entries
    if isinstance(category_name, int) or (
        isinstance(category_name, str) and category_name.strip().isdigit()
    ):
        target_cid = int(category_name)
        return [e for e in entries if e.category_id == target_cid]
    target = _norm(str(category_name))
    return [e for e in entries if _norm(e.category_name) == target]


def resolve_subcategory(
    id_or_name: int | str,
    taxonomy: TaxonomyStore | None = None,
) -> str | None:
    """Resolve subcategory_id or English/Arabic/alias name to kb_key (None if not found)."""
    entries = _get_store(taxonomy).entries()
    if isinstance(id_or_name, int) or (
        isinstance(id_or_name, str) and id_or_name.strip().isdigit()
    ):
        target_id = int(id_or_name)
        for e in entries:
            if e.subcategory_id == target_id:
                return e.kb_key
        return None

    target = _norm(str(id_or_name))
    if not target:
        return None
    for e in entries:
        candidates = [e.subcategory_name, e.subcategory_name_ar, *e.aliases]
        if any(_norm(c) == target for c in candidates):
            return e.kb_key
    return None


def kb_keys_for_category(
    category_name: int | str,
    taxonomy: TaxonomyStore | None = None,
) -> list[str]:
    """Return all kb_keys belonging to `category_name` (category_id or case-insensitive name)."""
    return [e.kb_key for e in list_subcategories(category_name, taxonomy=taxonomy)]


def category_of(
    kb_key: str,
    taxonomy: TaxonomyStore | None = None,
) -> str | None:
    """Return the ticket category_name for `kb_key`, or None if unknown."""
    for e in _get_store(taxonomy).entries():
        if e.kb_key == kb_key:
            return e.category_name
    return None
