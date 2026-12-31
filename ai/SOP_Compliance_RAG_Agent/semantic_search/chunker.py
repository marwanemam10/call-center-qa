"""Pure functions to convert raqeeb_kb.yaml into deterministic RAG chunks."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

KIND_AR: dict[str, str] = {
    "global_step": "خطوة عامة",
    "global_pitfall": "ممنوع عام",
    "required_step": "خطوة إلزامية",
    "fact": "معلومة",
    "pitfall": "ممنوع",
    "override": "استثناء",
}

SEVERITY_AR: dict[str, str] = {
    "critical": "جسيم",
    "major": "متوسط",
    "minor": "بسيط",
}


def load_kb(yaml_path: Path) -> dict[str, Any]:
    """Load the YAML knowledge base with UTF-8 encoding."""
    with yaml_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _normalize_src_q(src_q: int | list[int] | None) -> list[int]:
    if src_q is None:
        return []
    if isinstance(src_q, list):
        return [int(q) for q in src_q]
    return [int(src_q)]


def _resolve_questions(
    source_q: list[int],
    questions_map: dict[int, str] | None,
) -> list[str]:
    if not source_q or not questions_map:
        return []
    return [questions_map[q] for q in source_q if q in questions_map]


def _build_source_ref(source_section: str, source_q: list[int]) -> str:
    if not source_q:
        return "قاعدة عامة"
    q_str = ", ".join(f"Q{q}" for q in source_q)
    return f"{source_section} › {q_str}"


def _build_chunk_text(
    name_ar: str,
    section_type: str,
    severity: str | None,
    item_text: str,
    applies_when: str | None = None,
    sub_items: list[dict[str, Any]] | None = None,
    approved_alternatives: list[dict[str, Any]] | None = None,
    product: str | None = None,
) -> str:
    kind_ar = KIND_AR[section_type]
    sev_ar = SEVERITY_AR.get(severity) if severity else None
    if sev_ar:
        header = f"[{name_ar} | {kind_ar} | {sev_ar}]"
    else:
        header = f"[{name_ar} | {kind_ar}]"

    lines = [f"{header} {item_text}"]
    if applies_when:
        lines.append(f"شرط التطبيق: {applies_when}")
    if sub_items:
        joined = "، ".join(sub["text_ar"] for sub in sub_items)
        lines.append(f"بنود فرعية: {joined}")
    if approved_alternatives:
        joined = "، ".join(alt["text_ar"] for alt in approved_alternatives)
        lines.append(f"البدائل المعتمدة: {joined}")
    if product:
        lines.append(f"المنتج: {product}")
    return "\n".join(lines)


def _build_embed_text(
    text: str,
    source_questions: list[str],
    aliases: list[str],
) -> str:
    parts = [text]
    if source_questions:
        parts.append(f"أسئلة المصدر: {' | '.join(source_questions)}")
    if aliases:
        parts.append(f"مرادفات: {'، '.join(aliases)}")
    return "\n".join(parts)


def _make_item_chunk(
    *,
    kb_version: str,
    doc_name: str,
    category_id: str,
    group: str | None,
    name_ar: str,
    name_en: str,
    source_section: str,
    questions_map: dict[int, str] | None,
    aliases: list[str],
    section_type: str,
    item: dict[str, Any],
) -> dict[str, Any]:
    item_id = str(item["id"])
    chunk_id = f"{category_id}::{item_id}"
    item_text = item.get("text_ar") or item.get("ar") or ""
    severity = item.get("severity")
    applies_when = item.get("applies_when")
    product = item.get("product")
    sub_items = item.get("sub_items")
    approved_alternatives = item.get("approved_alternatives")

    source_q = _normalize_src_q(item.get("src_q"))
    source_questions = _resolve_questions(source_q, questions_map)
    source_ref = _build_source_ref(source_section, source_q)

    text = _build_chunk_text(
        name_ar=name_ar,
        section_type=section_type,
        severity=severity,
        item_text=item_text,
        applies_when=applies_when,
        sub_items=sub_items,
        approved_alternatives=approved_alternatives,
        product=product,
    )
    embed_text = _build_embed_text(text, source_questions, aliases)

    metadata: dict[str, Any] = {
        "chunk_id": chunk_id,
        "category_id": category_id,
        "kb_key": category_id,
        "group": group,
        "name_ar": name_ar,
        "name_en": name_en,
        "doc_name": doc_name,
        "kb_version": kb_version,
        "section_type": section_type,
        "item_id": item_id,
        "severity": severity,
        "mandatory": item.get("mandatory"),
        "applies_when": applies_when,
        "order": item.get("order"),
        "order_matters": item.get("order_matters"),
        "product": product,
        "status": item.get("status"),
        "source_section": source_section,
        "source_q": source_q,
        "source_questions": source_questions,
        "source_ref": source_ref,
        "item_json": json.dumps(item, ensure_ascii=False, sort_keys=True),
    }

    return {
        "chunk_id": chunk_id,
        "text": text,
        "embed_text": embed_text,
        "metadata": metadata,
    }


def _make_override_chunk(
    *,
    kb_version: str,
    doc_name: str,
    cat: dict[str, Any],
    override: dict[str, Any],
) -> dict[str, Any]:
    category_id = cat["category_id"]
    global_step = override["global_step"]
    behavior = override["behavior"]
    item_id = f"OVERRIDE::{global_step}"
    chunk_id = f"{category_id}::OVERRIDE::{global_step}"
    item_text = f"{global_step}: {behavior}"

    text = _build_chunk_text(
        name_ar=cat["name_ar"],
        section_type="override",
        severity=None,
        item_text=item_text,
    )
    embed_text = _build_embed_text(text, [], cat.get("aliases", []))

    metadata: dict[str, Any] = {
        "chunk_id": chunk_id,
        "category_id": category_id,
        "kb_key": category_id,
        "group": cat["group"],
        "name_ar": cat["name_ar"],
        "name_en": cat["name_en"],
        "doc_name": doc_name,
        "kb_version": kb_version,
        "section_type": "override",
        "item_id": item_id,
        "severity": None,
        "mandatory": None,
        "applies_when": None,
        "order": None,
        "order_matters": None,
        "product": None,
        "status": None,
        "source_section": cat["source_section"],
        "source_q": [],
        "source_questions": [],
        "source_ref": "قاعدة عامة",
        "item_json": json.dumps(override, ensure_ascii=False, sort_keys=True),
    }

    return {
        "chunk_id": chunk_id,
        "text": text,
        "embed_text": embed_text,
        "metadata": metadata,
    }


def _make_excluded_record(
    *,
    category_id: str,
    section_type: str,
    item: dict[str, Any],
) -> dict[str, Any]:
    item_id = str(item.get("id", ""))
    status = item.get("status")
    return {
        "chunk_id": f"{category_id}::{item_id}",
        "category_id": category_id,
        "item_id": item_id,
        "section_type": section_type,
        "status": status,
        "reason": f"status={status} (not verified)",
        "item_json": json.dumps(item, ensure_ascii=False, sort_keys=True),
    }


def chunk_kb(kb: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Convert a loaded KB dict into (verified_chunks, excluded_items)."""
    kb_version = str(kb["kb_version"])
    doc_name = str(kb["doc_name"])
    global_section = str(kb["global_source_section"])
    global_questions = kb.get("global_source_questions") or {}

    chunks: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    def handle_item(
        *,
        category_id: str,
        group: str | None,
        name_ar: str,
        name_en: str,
        source_section: str,
        questions_map: dict[int, str] | None,
        aliases: list[str],
        section_type: str,
        item: dict[str, Any],
    ) -> None:
        if item.get("status") == "verified":
            chunks.append(
                _make_item_chunk(
                    kb_version=kb_version,
                    doc_name=doc_name,
                    category_id=category_id,
                    group=group,
                    name_ar=name_ar,
                    name_en=name_en,
                    source_section=source_section,
                    questions_map=questions_map,
                    aliases=aliases,
                    section_type=section_type,
                    item=item,
                )
            )
        else:
            excluded.append(
                _make_excluded_record(
                    category_id=category_id,
                    section_type=section_type,
                    item=item,
                )
            )

    for step in kb.get("global_steps", []):
        handle_item(
            category_id="GLOBAL",
            group=None,
            name_ar="عام",
            name_en="Global",
            source_section=global_section,
            questions_map=global_questions,
            aliases=[],
            section_type="global_step",
            item=step,
        )

    for pit in kb.get("global_pitfalls", []):
        handle_item(
            category_id="GLOBAL",
            group=None,
            name_ar="عام",
            name_en="Global",
            source_section=global_section,
            questions_map=global_questions,
            aliases=[],
            section_type="global_pitfall",
            item=pit,
        )

    for cat in kb.get("categories", []):
        cid = cat["category_id"]
        group = cat["group"]
        name_ar = cat["name_ar"]
        name_en = cat["name_en"]
        source_section = cat["source_section"]
        questions_map = cat.get("source_questions") or {}
        aliases = cat.get("aliases") or []

        for ov in cat.get("overrides", []):
            chunks.append(
                _make_override_chunk(
                    kb_version=kb_version,
                    doc_name=doc_name,
                    cat=cat,
                    override=ov,
                )
            )

        for step in cat.get("required_steps", []):
            handle_item(
                category_id=cid,
                group=group,
                name_ar=name_ar,
                name_en=name_en,
                source_section=source_section,
                questions_map=questions_map,
                aliases=aliases,
                section_type="required_step",
                item=step,
            )

        for fact in cat.get("facts", []):
            handle_item(
                category_id=cid,
                group=group,
                name_ar=name_ar,
                name_en=name_en,
                source_section=source_section,
                questions_map=questions_map,
                aliases=aliases,
                section_type="fact",
                item=fact,
            )

        for pit in cat.get("pitfalls", []):
            handle_item(
                category_id=cid,
                group=group,
                name_ar=name_ar,
                name_en=name_en,
                source_section=source_section,
                questions_map=questions_map,
                aliases=aliases,
                section_type="pitfall",
                item=pit,
            )

    return chunks, excluded


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    """Write records deterministically as UTF-8 JSONL with LF line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
