"""Deterministic guardrails and verification for Agent 1 (no LLM)."""
from __future__ import annotations

import difflib
import functools
import os
import re
from pathlib import Path
from typing import Any

import yaml

from ai.SOP_Compliance_RAG_Agent.sop_compliance.schemas import (
    ComplianceResult,
    EvidenceQuote,
    ExtraFactResult,
    ItemComplianceResult,
    OrderCheckResult,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import ChecklistItem
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput

_DEFAULT_KB_PATH = Path(__file__).resolve().parents[2] / "kb" / "raqeeb_kb.yaml"

_ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL_RE = re.compile(r"\u0640")
_PUNCT_RE = re.compile(r"[^\w\s\u0600-\u06FF.]", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")

_EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

_UNITS: dict[str, int] = {
    "صفر": 0,
    "واحد": 1,
    "واحده": 1,
    "احد": 1,
    "اتنين": 2,
    "اثنين": 2,
    "تلاته": 3,
    "ثلاثه": 3,
    "تلات": 3,
    "ثلاث": 3,
    "اربعه": 4,
    "اربع": 4,
    "خمسه": 5,
    "خمس": 5,
    "سته": 6,
    "ست": 6,
    "سبعه": 7,
    "سبع": 7,
    "تمانيه": 8,
    "ثمانيه": 8,
    "تمن": 8,
    "ثمان": 8,
    "تسعه": 9,
    "تسع": 9,
    "عشره": 10,
    "عشر": 10,
    "حداشر": 11,
    "احد عشر": 11,
    "اتناشر": 12,
    "اثنا عشر": 12,
    "تلاتاشر": 13,
    "ثلاثه عشر": 13,
    "اربعتاشر": 14,
    "خمستاشر": 15,
    "ستاشر": 16,
    "سبعتاشر": 17,
    "تمنتاشر": 18,
    "تسعتاشر": 19,
}

_TENS: dict[str, int] = {
    "عشرين": 20,
    "عشرون": 20,
    "تلاتين": 30,
    "ثلاثين": 30,
    "اربعين": 40,
    "خمسين": 50,
    "ستين": 60,
    "سبعين": 70,
    "تمانين": 80,
    "ثمانين": 80,
    "تسعين": 90,
}

_HUNDREDS: dict[str, int] = {
    "ميه": 100,
    "مائه": 100,
    "ميت": 100,
    "ميتين": 200,
    "مائتين": 200,
    "تلتميه": 300,
    "ثلاثمائه": 300,
    "ربعميه": 400,
    "اربعمائه": 400,
    "خمسميه": 500,
    "خمسمائه": 500,
    "ستميه": 600,
    "ستمائه": 600,
    "سبعميه": 700,
    "سبعمائه": 700,
    "تمنميه": 800,
    "ثمانمائه": 800,
    "تسعميه": 900,
    "تسعمائه": 900,
}

_SCALES: dict[str, int] = {
    "الف": 1000,
    "الاف": 1000,
    "الفين": 2000,
    "مليون": 1_000_000,
    "مليونين": 2_000_000,
}


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for deterministic quote and number comparison."""
    s = text.translate(_EASTERN_DIGITS)
    s = _ARABIC_DIACRITICS_RE.sub("", s)
    s = _TATWEEL_RE.sub("", s)
    s = re.sub(r"[أإآ]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي")
    s = _PUNCT_RE.sub(" ", s)
    s = _WHITESPACE_RE.sub(" ", s).strip().lower()
    return s


def verify_quote_in_turn(
    quote: str,
    turn_text: str,
    *,
    fuzzy_threshold: float = 0.85,
) -> bool:
    """Return True if `quote` matches `turn_text` after Arabic normalization."""
    norm_q = normalize_arabic(quote)
    norm_t = normalize_arabic(turn_text)
    if not norm_q or not norm_t:
        return False
    if norm_q in norm_t:
        return True

    q_words = norm_q.split()
    t_words = norm_t.split()
    if not q_words or not t_words:
        return False

    win_min = max(1, len(q_words) - 1)
    win_max = min(len(t_words), len(q_words) + 1)
    for w_len in range(win_min, win_max + 1):
        for i in range(0, len(t_words) - w_len + 1):
            candidate = " ".join(t_words[i : i + w_len])
            if difflib.SequenceMatcher(None, norm_q, candidate).ratio() >= fuzzy_threshold:
                return True
    return False


def _is_customer_confirmation_subitem(item_id: str, label: str) -> bool:
    if item_id != "G-CLOSE":
        return False
    norm_label = normalize_arabic(label)
    return "العميل" in norm_label or "customer" in norm_label


def _validate_evidence_list(
    evidences: list[EvidenceQuote],
    turn_map: dict[int, Any],
    *,
    allow_customer: bool = False,
) -> tuple[bool, list[str]]:
    """Validate every EvidenceQuote against the actual call turns."""
    errors: list[str] = []
    for ev in evidences:
        turn = turn_map.get(ev.turn_index)
        if turn is None:
            errors.append(f"turn_index {ev.turn_index} does not exist in call.turns")
            continue
        if turn.role != ev.speaker_role:
            errors.append(
                f"turn {ev.turn_index} has role {turn.role!r}, not {ev.speaker_role!r}"
            )
            continue
        if not allow_customer and ev.speaker_role != "employee":
            errors.append(
                f"turn {ev.turn_index} speaker_role must be 'employee', got {ev.speaker_role!r}"
            )
            continue
        if not verify_quote_in_turn(ev.quote, turn.text):
            errors.append(
                f"quote {ev.quote!r} not found in turn {ev.turn_index}"
            )
    return (len(errors) == 0), errors


@functools.lru_cache(maxsize=4)
def _load_kb_facts_category_map(kb_path_str: str) -> dict[str, str]:
    """Load verified fact_id -> category_id mapping from raqeeb_kb.yaml."""
    path = Path(kb_path_str)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mapping: dict[str, str] = {}
    for cat in data.get("categories", []):
        cat_id = str(cat.get("category_id", ""))
        for fact in cat.get("facts", []):
            if fact.get("status") != "verified":
                continue
            fid = str(fact.get("id", ""))
            if fid and cat_id:
                mapping[fid] = cat_id
    return mapping


def verify_evidence(
    result: ComplianceResult,
    agent_input: AgentInput,
    *,
    kb_path: Path | None = None,
) -> list[str]:
    """Verify all cited evidence quotes; downgrade invalid items and drop invalid extra_facts."""
    turn_map = {t.turn_index: t for t in agent_input.call.turns}
    checklist_map = {c.item_id: c for c in agent_input.checklist}
    reasons: list[str] = []

    for item in result.items:
        c_item = checklist_map.get(item.item_id)
        is_fixed_na = bool(c_item and c_item.fixed_status == "not_applicable")

        if (
            item.status in ("done", "violated", "stated_correctly", "stated_incorrectly")
            and not item.evidence
            and not is_fixed_na
        ):
            item.status = "cannot_evaluate"
            reasons.append(
                f"Evidence verification failed for {item.item_id}: missing quote for {item.status}"
            )
        elif item.evidence:
            ok, errs = _validate_evidence_list(
                item.evidence, turn_map, allow_customer=False
            )
            if not ok:
                reasons.append(
                    f"Evidence verification failed for {item.item_id}: {'; '.join(errs)}"
                )
                if item.status in ("done", "violated", "stated_correctly", "stated_incorrectly"):
                    item.status = "cannot_evaluate"

        for sub in item.sub_items:
            allow_cust = _is_customer_confirmation_subitem(item.item_id, sub.label)
            if sub.status == "done" and not sub.evidence:
                sub.status = "cannot_evaluate"
                reasons.append(
                    f"Sub-item evidence missing for {item.item_id} ({sub.label})"
                )
            elif sub.evidence:
                ok, errs = _validate_evidence_list(
                    sub.evidence, turn_map, allow_customer=allow_cust
                )
                if not ok:
                    reasons.append(
                        f"Sub-item evidence failed for {item.item_id} ({sub.label}): {'; '.join(errs)}"
                    )
                    if sub.status == "done":
                        sub.status = "cannot_evaluate"

    kb_file = kb_path or _DEFAULT_KB_PATH
    kb_facts_map = _load_kb_facts_category_map(str(kb_file))
    kept_extra_facts: list[ExtraFactResult] = []
    for ef in result.extra_facts:
        actual_cat = kb_facts_map.get(ef.item_id)
        if actual_cat is None:
            reasons.append(f"Dropped extra_fact {ef.item_id}: unknown KB fact id")
            continue
        if actual_cat == agent_input.kb_key:
            reasons.append(
                f"Dropped extra_fact {ef.item_id}: belongs to active category {agent_input.kb_key}"
            )
            continue
        if not ef.evidence:
            reasons.append(f"Dropped extra_fact {ef.item_id}: missing verified employee quote")
            continue
        ok, errs = _validate_evidence_list(ef.evidence, turn_map, allow_customer=False)
        if not ok:
            reasons.append(
                f"Dropped extra_fact {ef.item_id}: {'; '.join(errs)}"
            )
            continue
        kept_extra_facts.append(ef)
    result.extra_facts = kept_extra_facts

    return reasons


def check_completeness(
    items: list[ItemComplianceResult],
    checklist: list[ChecklistItem],
) -> list[str]:
    """Verify every checklist item_id appears exactly once and no unknown IDs exist."""
    expected_ids = [c.item_id for c in checklist]
    expected_set = set(expected_ids)
    seen: dict[str, int] = {}
    errors: list[str] = []

    for item in items:
        seen[item.item_id] = seen.get(item.item_id, 0) + 1
        if item.item_id not in expected_set:
            errors.append(f"Unknown item_id: {item.item_id!r}")

    for eid in expected_ids:
        count = seen.get(eid, 0)
        if count == 0:
            errors.append(f"Missing item_id: {eid!r}")
        elif count > 1:
            errors.append(f"Duplicate item_id: {eid!r} (count={count})")

    return errors


def parse_arabic_numbers(text: str) -> list[float]:
    """Extract numeric values from Arabic digits and Egyptian/Standard Arabic number words."""
    norm = normalize_arabic(text)
    if not norm:
        return []

    results: list[float] = []

    # 1. Extract explicit numeric literals (e.g., 30,000 or 3.9 or 250)
    # Remove commas inside numbers like 30,000 -> 30000
    digit_text = re.sub(r"(?<=\d),(?=\d)", "", text.translate(_EASTERN_DIGITS))
    for m in re.finditer(r"\b\d+(?:\.\d+)?\b", digit_text):
        try:
            results.append(float(m.group(0)))
        except ValueError:
            pass

    # 2. Parse Arabic number words sequentially
    tokens = norm.split()
    i = 0
    while i < len(tokens):
        # Strip leading conjunction "و" when attached to a number word (e.g., "وعشرين", "وتلاتين")
        tok = tokens[i]
        val, consumed = _consume_number_phrase(tokens, i)
        if consumed > 0 and val is not None:
            results.append(float(val))
            i += consumed
        else:
            # Handle attached "و" on single token if not consumed as phrase
            if tok.startswith("و") and len(tok) > 2:
                stripped_tokens = [tok[1:]] + tokens[i + 1 :]
                val2, consumed2 = _consume_number_phrase(stripped_tokens, 0)
                if consumed2 > 0 and val2 is not None:
                    results.append(float(val2))
                    i += consumed2
                    continue
            i += 1

    # Deduplicate preserving order
    deduped: list[float] = []
    for n in results:
        if n not in deduped:
            deduped.append(n)
    return deduped


def _strip_conj_waw(tok: str) -> str:
    if tok.startswith("و") and len(tok) > 2:
        cand = tok[1:]
        if cand in _UNITS or cand in _TENS or cand in _HUNDREDS or cand in _SCALES:
            return cand
    return tok


def _consume_number_phrase(tokens: list[str], start: int) -> tuple[float | None, int]:
    """Consume a contiguous Arabic number word phrase starting at `start`."""
    total = 0.0
    current = 0.0
    consumed = 0
    i = start

    while i < len(tokens):
        raw = tokens[i]
        tok = _strip_conj_waw(raw) if consumed > 0 else raw

        if tok in _UNITS:
            current += _UNITS[tok]
            consumed += 1
        elif tok in _TENS:
            current += _TENS[tok]
            consumed += 1
        elif tok in _HUNDREDS:
            current += _HUNDREDS[tok]
            consumed += 1
        elif tok in _SCALES:
            scale = _SCALES[tok]
            if tok in ("الفين", "مليونين"):
                total += scale
                current = 0.0
            else:
                mult = current if current > 0 else 1.0
                total += mult * scale
                current = 0.0
            consumed += 1
        elif consumed > 0 and raw == "و":
            consumed += 1
        else:
            break
        i += 1

    if consumed == 0:
        return None, 0
    # Don't count trailing standalone "و"
    if tokens[start + consumed - 1] == "و":
        consumed -= 1
    if consumed == 0:
        return None, 0
    return total + current, consumed


@functools.lru_cache(maxsize=4)
def _load_kb_fact_values(kb_path_str: str) -> dict[str, dict[str, Any]]:
    """Load fact `values` dicts keyed by fact ID from raqeeb_kb.yaml (read-only)."""
    path = Path(kb_path_str)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    fact_values: dict[str, dict[str, Any]] = {}
    for cat in data.get("categories", []):
        for fact in cat.get("facts", []):
            fid = str(fact.get("id", ""))
            vals = fact.get("values")
            if fid and isinstance(vals, dict) and vals:
                fact_values[fid] = vals
    return fact_values


def verify_fact_numbers(
    result: ComplianceResult,
    agent_input: AgentInput,
    *,
    kb_path: Path | None = None,
) -> list[str]:
    """Compare Arabic/digit numbers in stated_value/evidence against KB fact `values`."""
    kb_file = kb_path or _DEFAULT_KB_PATH
    kb_values_map = _load_kb_fact_values(str(kb_file))
    reasons: list[str] = []

    all_facts: list[ItemComplianceResult | ExtraFactResult] = [
        item for item in result.items if item.group == "fact"
    ] + list(result.extra_facts)

    for fact in all_facts:
        kb_vals = kb_values_map.get(fact.item_id)
        if not kb_vals:
            continue

        if not fact.kb_value:
            fact.kb_value = ", ".join(f"{k}={v}" for k, v in kb_vals.items())

        if fact.status not in ("stated_correctly", "stated_incorrectly"):
            continue

        source_text = fact.stated_value or " ".join(ev.quote for ev in fact.evidence)
        stated_nums = parse_arabic_numbers(source_text)
        if not stated_nums:
            continue

        expected_nums = {
            float(v) for v in kb_vals.values() if isinstance(v, (int, float))
        }
        if not expected_nums:
            continue

        # If any stated number is not in expected KB numbers, or none of the expected numbers match
        mismatched = [n for n in stated_nums if n not in expected_nums]
        if mismatched:
            if fact.status != "stated_incorrectly":
                fact.status = "stated_incorrectly"
                fact.reason_ar = (
                    f"ذكر الموظف قيمة رقمية ({mismatched}) تخالف القيمة المعتمدة في قاعدة المعرفة "
                    f"({sorted(expected_nums)})."
                )
            reasons.append(
                f"Fact {fact.item_id} numeric mismatch: stated={stated_nums}, kb={sorted(expected_nums)}"
            )

    return reasons


def _turn_bounds(item: ItemComplianceResult | None) -> tuple[int | None, int | None]:
    if item is None or not item.evidence:
        return None, None
    turns = [ev.turn_index for ev in item.evidence]
    return min(turns), max(turns)


def run_order_checks(
    result: ComplianceResult,
    agent_input: AgentInput,
) -> list[OrderCheckResult]:
    """Run deterministic chronological order checks using turn_index."""
    item_map = {item.item_id: item for item in result.items}
    checks: list[OrderCheckResult] = []

    is_lost_stolen = agent_input.kb_key == "CARD_LOST_STOLEN"

    # 1. CARD_LOST_STOLEN override: LS-01 (block card) before detailed verification (G-VERIFY / LS-03)
    if is_lost_stolen and "LS-01" in item_map:
        ls01 = item_map["LS-01"]
        ls01_min, _ = _turn_bounds(ls01)
        target_id = "LS-03" if "LS-03" in item_map and item_map["LS-03"].evidence else "G-VERIFY"
        target = item_map.get(target_id)
        target_min, _ = _turn_bounds(target)

        if ls01.status in ("done", "partial") and ls01_min is not None:
            if target is not None and target.status in ("done", "partial") and target_min is not None:
                passed = ls01_min <= target_min
                checks.append(
                    OrderCheckResult(
                        rule_id="ORDER-LS-01-BEFORE-VERIFY",
                        description_ar="إيقاف الكارت المسروق/المفقود (LS-01) قبل التحقق التفصيلي",
                        passed=passed,
                        first_item_id="LS-01",
                        first_turn_index=ls01_min,
                        second_item_id=target_id,
                        second_turn_index=target_min,
                        reason_ar=(
                            "تم إيقاف الكارت قبل التحقق التفصيلي وفقاً للاستثناء."
                            if passed
                            else "تأخر إيقاف الكارت إلى ما بعد التحقق التفصيلي."
                        ),
                    )
                )
            else:
                checks.append(
                    OrderCheckResult(
                        rule_id="ORDER-LS-01-BEFORE-VERIFY",
                        description_ar="إيقاف الكارت المسروق/المفقود (LS-01) قبل التحقق التفصيلي",
                        passed=True,
                        first_item_id="LS-01",
                        first_turn_index=ls01_min,
                        second_item_id=target_id,
                        second_turn_index=None,
                        reason_ar="تم إيقاف الكارت فوراً دون تأخير بالتحقق التفصيلي.",
                    )
                )

    # 2. Standard G-VERIFY before disclosure (category facts / category steps), unless CARD_LOST_STOLEN
    if not is_lost_stolen and "G-VERIFY" in item_map:
        g_verify = item_map["G-VERIFY"]
        _, verify_max = _turn_bounds(g_verify)
        # Earliest disclosure turn among category facts or category_step items
        disclosure_candidates: list[tuple[int, str]] = []
        for c_item in agent_input.checklist:
            if c_item.group in ("fact", "category_step"):
                res_item = item_map.get(c_item.item_id)
                if res_item and res_item.status in ("done", "partial", "stated_correctly", "stated_incorrectly"):
                    t_min, _ = _turn_bounds(res_item)
                    if t_min is not None:
                        disclosure_candidates.append((t_min, c_item.item_id))

        if disclosure_candidates and g_verify.status in ("done", "partial") and verify_max is not None:
            first_disc_turn, first_disc_id = min(disclosure_candidates, key=lambda x: x[0])
            passed = verify_max <= first_disc_turn
            checks.append(
                OrderCheckResult(
                    rule_id="ORDER-VERIFY-BEFORE-DISCLOSURE",
                    description_ar="التحقق من الهوية (G-VERIFY) قبل الإفصاح عن أي بيانات",
                    passed=passed,
                    first_item_id="G-VERIFY",
                    first_turn_index=verify_max,
                    second_item_id=first_disc_id,
                    second_turn_index=first_disc_turn,
                    reason_ar=(
                        "اكتمل التحقق من الهوية قبل الإفصاح عن البيانات."
                        if passed
                        else f"حدث إفصاح في الدور {first_disc_turn} ({first_disc_id}) قبل اكتمال التحقق في الدور {verify_max}."
                    ),
                )
            )

    # 3. Any checklist items with order_matters=True
    ordered_items = [
        c for c in agent_input.checklist if c.order is not None
    ]
    if any(c.order_matters for c in ordered_items):
        # Group by category/global prefix and check pairs where order_a < order_b
        sorted_ordered = sorted(ordered_items, key=lambda c: c.order or 0)
        for idx_a, c_a in enumerate(sorted_ordered):
            for c_b in sorted_ordered[idx_a + 1 :]:
                if not (c_a.order_matters or c_b.order_matters):
                    continue
                if (c_a.order or 0) >= (c_b.order or 0):
                    continue
                # LS-02 ("أخذ اسم العميل فقط كتحقق سريع قبل القفل") intentionally precedes LS-01
                if c_a.item_id == "LS-01" and c_b.item_id == "LS-02":
                    continue
                res_a = item_map.get(c_a.item_id)
                res_b = item_map.get(c_b.item_id)
                if not res_a or not res_b:
                    continue
                if res_a.status in ("done", "partial") and res_b.status in ("done", "partial"):
                    t_a, _ = _turn_bounds(res_a)
                    t_b, _ = _turn_bounds(res_b)
                    if t_a is not None and t_b is not None:
                        passed = t_a <= t_b
                        checks.append(
                            OrderCheckResult(
                                rule_id=f"ORDER-{c_a.item_id}-BEFORE-{c_b.item_id}",
                                description_ar=f"تنفيذ {c_a.item_id} (ترتيب {c_a.order}) قبل {c_b.item_id} (ترتيب {c_b.order})",
                                passed=passed,
                                first_item_id=c_a.item_id,
                                first_turn_index=t_a,
                                second_item_id=c_b.item_id,
                                second_turn_index=t_b,
                                reason_ar=(
                                    f"التزم الموظف بالترتيب بين {c_a.item_id} و{c_b.item_id}."
                                    if passed
                                    else f"خالف الموظف الترتيب: {c_b.item_id} في الدور {t_b} قبل {c_a.item_id} في الدور {t_a}."
                                ),
                            )
                        )

    return checks


def verify_and_finalize(
    result: ComplianceResult,
    agent_input: AgentInput,
    *,
    kb_path: Path | None = None,
) -> ComplianceResult:
    """Run all deterministic guardrails and compute call-level eval_status & review_reasons."""
    review_reasons = list(result.review_reasons)

    # 1. Evidence quote verification (including extra_facts KB + quote validation)
    ev_reasons = verify_evidence(result, agent_input, kb_path=kb_path)
    review_reasons.extend(ev_reasons)

    # 2. Fact number comparison
    fact_reasons = verify_fact_numbers(result, agent_input, kb_path=kb_path)
    review_reasons.extend(fact_reasons)

    # 3. Deterministic order checks
    order_checks = run_order_checks(result, agent_input)
    result.order_checks = order_checks
    for oc in order_checks:
        if oc.passed is False:
            review_reasons.append(f"Order check failed ({oc.rule_id}): {oc.reason_ar}")

    # 4. Call-level needs_review triggers
    if not any(t.role == "employee" for t in agent_input.call.turns):
        review_reasons.append("no employee turns identified")
        result.eval_status = "cannot_evaluate"

    if agent_input.category_source in ("guessed", "guessed_within_category"):
        review_reasons.append(
            f"Category was {agent_input.category_source} (not directly from ticket)"
        )

    if agent_input.needs_review:
        if agent_input.review_reasons:
            review_reasons.extend(agent_input.review_reasons)
        else:
            review_reasons.append("Upstream pipeline flagged agent_input.needs_review=True")
    elif agent_input.review_reasons:
        review_reasons.extend(agent_input.review_reasons)

    # Critical items with cannot_evaluate or low-confidence decisions
    try:
        min_conf = float(os.getenv("RAQEEB_AGENT1_MIN_CONFIDENCE", "0.6"))
    except ValueError:
        min_conf = 0.6

    checklist_map = {c.item_id: c for c in agent_input.checklist}
    cannot_eval_count = 0
    for item in result.items:
        c_item = checklist_map.get(item.item_id)
        sev = item.severity or (c_item.severity if c_item else None)
        if item.status == "cannot_evaluate":
            cannot_eval_count += 1
            if sev == "critical":
                review_reasons.append(
                    f"Critical item {item.item_id} has status 'cannot_evaluate'"
                )
        elif (
            sev == "critical"
            and item.status in ("done", "missed", "violated", "stated_incorrectly")
            and item.confidence < min_conf
        ):
            review_reasons.append(
                f"Low confidence ({item.confidence:.2f} < {min_conf:.2f}) on critical item {item.item_id} ({item.status})"
            )

    total_items = len(result.items)
    if total_items > 0 and (cannot_eval_count >= 3 or (cannot_eval_count / total_items) > 0.30):
        review_reasons.append(
            f"Too many cannot_evaluate items ({cannot_eval_count}/{total_items})"
        )

    # Deduplicate review_reasons preserving order
    deduped_reasons: list[str] = []
    for r in review_reasons:
        if r not in deduped_reasons:
            deduped_reasons.append(r)

    result.review_reasons = deduped_reasons
    if result.eval_status != "cannot_evaluate":
        result.eval_status = "needs_review" if deduped_reasons else "evaluated"

    return result
