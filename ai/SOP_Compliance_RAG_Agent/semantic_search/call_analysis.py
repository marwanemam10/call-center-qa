"""Pure call-analysis functions for diarized transcripts (no LLM, no grading verdicts)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import ChecklistItem
from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import load_kb
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import Embedder, KBIndex, l2_normalize

DEFAULT_KB_PATH = Path(__file__).resolve().parents[3] / "ai" / "kb" / "raqeeb_kb.yaml"
DEFAULT_WINDOW_SIZE = int(os.environ.get("RAQEEB_WINDOW_SIZE", "12"))
DEFAULT_WINDOW_STRIDE = int(os.environ.get("RAQEEB_WINDOW_STRIDE", "6"))
EVIDENCE_DISCLAIMER = "جمل مشابهة، وليست حكماً نهائياً (Similar sentences, not a verdict)"

_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_TRAILING_PUNCT = "؟،.!?,:؛"

_EMPLOYEE_LABELS = {"agent", "employee", "staff", "rep", "csr", "موظف"}
_CUSTOMER_LABELS = {"customer", "client", "caller", "user", "عميل"}
_UNKNOWN_LABELS = {"unknown", "غير معروف"}


class CallTurn(BaseModel):
    """Single speaker turn in a diarized call."""

    turn_index: int
    speaker: str
    role: Literal["employee", "customer", "unknown"]
    start: float
    end: float
    text: str


class Call(BaseModel):
    """Loaded and validated diarized call."""

    call_id: str | None = None
    employee_id: str | None = None
    audio_path: str | None = None
    duration: float | None = None
    turns: list[CallTurn]
    employee_speaker: str
    role_rule: str
    role_source: Literal["from_diarization", "bank_name_rule"] = "bank_name_rule"
    asr_needs_review: bool = False
    unknown_speaker_ratio: float = 0.0
    provided_kb_key: str | None = None
    provided_category: int | str | None = None
    provided_subcategory: str | None = None
    provided_subcategory_id: int | str | None = None
    category_source: Literal["from_ticket", "guessed"] = "guessed"
    warnings: list[str] = Field(default_factory=list)


class CategoryGuess(BaseModel):
    """Ranked category candidate from unfiltered KB search."""

    kb_key: str
    name_ar: str
    score: float
    top_chunk_id: str


class CategoryGuessResult(BaseModel):
    """Primary (first 2 customer turns) and secondary (all customer turns) category guesses."""

    first_two_turns: list[CategoryGuess]
    all_turns: list[CategoryGuess]


class EvidenceMatch(BaseModel):
    """Single employee turn matched by best word-window cosine similarity."""

    turn_index: int
    speaker: str
    start: float
    end: float
    text: str
    matched_window: str
    score: float


class SubItemEvidence(BaseModel):
    """Top-1 matched employee turn for a single checklist sub-item."""

    sub_item_text: str
    match: EvidenceMatch | None = None


class ChecklistEvidence(BaseModel):
    """Top-N similar employee turns + sub-item matches for a checklist step/forbidden item."""

    item_id: str
    group: str
    disclaimer: str = EVIDENCE_DISCLAIMER
    matches: list[EvidenceMatch] = Field(default_factory=list)
    sub_item_matches: list[SubItemEvidence] = Field(default_factory=list)
    evidence_union: list[EvidenceMatch] = Field(default_factory=list)


class FactMatch(BaseModel):
    """Single KB fact matched to an employee turn via best word window."""

    chunk_id: str
    item_id: str
    kb_key: str
    name_ar: str
    text: str
    matched_window: str
    score: float
    cross_category: bool = False


class TurnFacts(BaseModel):
    """Top-N KB facts matched for one employee turn."""

    turn_index: int
    start: float
    end: float
    text: str
    matches: list[FactMatch] = Field(default_factory=list)


class ExpectedItemComparison(BaseModel):
    """Comparison of one item in *.expected.json against retrieval results."""

    item_id: str
    expected_status: str
    status_icon: Literal["✅", "⚠️", "➖"]
    found_in_top1: bool = False
    found_in_top2: bool = False
    has_evidence: bool = False
    is_cross_category: bool = False
    cross_category_key: str | None = None
    reason: str | None = None
    expected_turn_starts: list[float] = Field(default_factory=list)


class ExpectedSummary(BaseModel):
    """Summary metrics for comparing retrieval against *.expected.json."""

    total_with_evidence: int
    found_in_top1: int
    found_in_top2: int
    avg_pool_size: float = 0.0
    cross_category_facts_found: int
    comparisons: list[ExpectedItemComparison]


def normalize_arabic(text: str) -> str:
    """Strip Arabic diacritics/tatweel and unify alef/teh-marbuta/alef-maksura."""
    cleaned = _DIACRITICS_RE.sub("", text)
    cleaned = (
        cleaned.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ة", "ه")
        .replace("ى", "ي")
    )
    return " ".join(cleaned.split())


def get_bank_name_ar(kb_path: Path = DEFAULT_KB_PATH) -> str:
    """Read `bank_ar` from the KB YAML (never hardcoded)."""
    kb = load_kb(kb_path)
    return str(kb.get("bank_ar", "")).strip()


def make_word_windows(
    text: str,
    window: int | None = None,
    stride: int | None = None,
) -> list[str]:
    """Split text into overlapping word windows (default window=12, stride=6)."""
    win = DEFAULT_WINDOW_SIZE if window is None else max(1, window)
    step = DEFAULT_WINDOW_STRIDE if stride is None else max(1, stride)
    words = text.split()
    if len(words) <= win:
        return [text.strip()] if words else [""]
    windows: list[str] = []
    i = 0
    while i < len(words):
        chunk = words[i : i + win]
        windows.append(" ".join(chunk))
        if i + win >= len(words):
            break
        i += step
    return windows


def _apply_corrections(text: str, corrections: list[dict[str, Any]]) -> str:
    updated = text
    for corr in corrections:
        src = str(corr.get("from", ""))
        dst = str(corr.get("to", ""))
        if not src:
            continue
        if src in updated:
            updated = updated.replace(src, dst)
            continue
        src_stripped = src.rstrip(_TRAILING_PUNCT)
        if src_stripped and src_stripped in updated:
            dst_stripped = dst.rstrip(_TRAILING_PUNCT)
            updated = updated.replace(src_stripped, dst_stripped)
    return updated


def _turns_from_words(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    for w in words:
        spk = str(w.get("speaker", "speaker_0"))
        token = str(w.get("word", "")).strip()
        start = float(w["start"])
        end = float(w["end"])
        if not turns or turns[-1]["speaker"] != spk:
            turns.append({"speaker": spk, "start": start, "end": end, "text": token})
        else:
            turns[-1]["end"] = max(turns[-1]["end"], end)
            turns[-1]["text"] = f"{turns[-1]['text']} {token}".strip()
    return turns


def _check_mixed_speakers(
    segments: list[dict[str, Any]],
    words: list[dict[str, Any]],
) -> list[str]:
    if not segments or not words:
        return []
    warnings: list[str] = []
    for idx, seg in enumerate(segments):
        s_start = float(seg["start"])
        s_end = float(seg["end"])
        seg_speakers = set()
        for w in words:
            w_mid = (float(w["start"]) + float(w["end"])) / 2.0
            if s_start - 0.01 <= w_mid <= s_end + 0.01:
                seg_speakers.add(str(w.get("speaker", "")))
        if len(seg_speakers) > 1:
            warnings.append(
                f"تحذير فصل المتحدثين: المقطع #{idx + 1} ({s_start:.2f}s–{s_end:.2f}s) "
                f"يحتوي على كلمات من أكثر من متحدث ({', '.join(sorted(seg_speakers))})."
            )
    return warnings


def _detect_roles(
    raw_turns: list[dict[str, Any]],
    bank_ar: str,
) -> tuple[str, str, Literal["from_diarization", "bank_name_rule"]]:
    if not raw_turns:
        return "speaker_0", "لا توجد مقاطع؛ تم افتراض speaker_0 كموظف", "bank_name_rule"

    non_unknown_turns = [
        t for t in raw_turns if str(t["speaker"]).strip().lower() not in _UNKNOWN_LABELS
    ]
    if not non_unknown_turns:
        return "", "لم يتم تحديد أي متحدث موظف (جميع المقاطع غير معروفة)", "from_diarization"

    speakers = {str(t["speaker"]) for t in raw_turns}
    explicit_emp = [s for s in speakers if s.strip().lower() in _EMPLOYEE_LABELS]
    explicit_cust = [s for s in speakers if s.strip().lower() in _CUSTOMER_LABELS]
    explicit_unk = [s for s in speakers if s.strip().lower() in _UNKNOWN_LABELS]
    if explicit_emp and (explicit_cust or explicit_unk or len(speakers) == 1):
        emp = explicit_emp[0]
        return emp, f"أدوار المتحدثين محددة مباشرة من التسميات ({emp})", "from_diarization"
    if explicit_unk and explicit_cust and not explicit_emp:
        return "", "لم يتم تحديد أي متحدث موظف من التسميات", "from_diarization"

    norm_bank = normalize_arabic(bank_ar)
    tokens_to_match = [t for t in (norm_bank, "رقيب", "ببنك") if t]

    for turn in non_unknown_turns[:3]:
        norm_text = normalize_arabic(str(turn["text"]))
        for tok in tokens_to_match:
            if tok in norm_text:
                spk = str(turn["speaker"])
                return (
                    spk,
                    f"تم تحديد الموظف ({spk}) لذكر اسم البنك «{bank_ar}» في أول 3 أدوار",
                    "bank_name_rule",
                )

    first_spk = str(non_unknown_turns[0]["speaker"])
    return (
        first_spk,
        f"لم يُذكر اسم البنك في أول 3 أدوار؛ تم اعتبار المتحدث الأول ({first_spk}) موظفاً",
        "bank_name_rule",
    )


def _extract_ticket_fields(
    data: dict[str, Any],
    call_path: Path | None,
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    if call_path is not None:
        ticket_path = call_path.with_suffix(".ticket.json")
        if ticket_path.exists():
            with ticket_path.open("r", encoding="utf-8") as f:
                merged.update(json.load(f))
    merged.update(data)

    raw_cat_id = merged.get("category_id")
    cat_id_is_numeric = isinstance(raw_cat_id, int) or (
        isinstance(raw_cat_id, str) and raw_cat_id.strip().isdigit()
    )
    kb_key = merged.get("kb_key") or (raw_cat_id if raw_cat_id and not cat_id_is_numeric else None)
    category = merged.get("category") or merged.get("category_name") or (
        raw_cat_id if cat_id_is_numeric else None
    )
    subcategory = merged.get("subcategory") or merged.get("subcategory_name")
    subcategory_id = merged.get("subcategory_id")
    return {
        "kb_key": str(kb_key) if kb_key else None,
        "category": category if isinstance(category, int) else (str(category) if category else None),
        "subcategory": str(subcategory) if subcategory else None,
        "subcategory_id": subcategory_id,
    }


def load_call(
    path_or_dict: Path | str | dict[str, Any],
    bank_ar: str | None = None,
    kb_path: Path = DEFAULT_KB_PATH,
) -> Call:
    """Load a diarized call JSON, apply corrections, validate speakers, and assign roles."""
    call_path: Path | None = None
    if isinstance(path_or_dict, (Path, str)):
        call_path = Path(path_or_dict)
        with call_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = path_or_dict

    resolved_bank = bank_ar if bank_ar is not None else get_bank_name_ar(kb_path)
    warnings: list[str] = []

    asr_needs_review = bool(data.get("needs_review"))
    if asr_needs_review:
        reasons = ", ".join(str(r) for r in data.get("review_reasons", []))
        suffix = f" ({reasons})" if reasons else ""
        warnings.append(f"المكالمة تحتاج مراجعة بشرية (needs_review=true){suffix}.")

    words = data.get("words") or []
    diarized = data.get("diarized_segments")
    segments = data.get("segments")
    if diarized is not None:
        raw_turns = [dict(seg) for seg in diarized]
        if words:
            warnings.extend(_check_mixed_speakers(raw_turns, words))
        else:
            warnings.append("تم تخطي فحص تداخل المتحدثين لعدم وجود قائمة الكلمات (words).")
    elif segments is not None:
        raw_turns = [dict(seg) for seg in segments]
        if words:
            warnings.extend(_check_mixed_speakers(raw_turns, words))
    else:
        raw_turns = _turns_from_words(words)
        warnings.append("تمت إعادة بناء الأدوار من قائمة الكلمات لعدم وجود diarized_segments.")

    is_judged_format = diarized is None and segments is not None
    corrections = data.get("corrections") or []
    if not (is_judged_format and data.get("judge_applied", False)):
        for seg in raw_turns:
            seg["text"] = _apply_corrections(str(seg.get("text", "")), corrections)

    employee_speaker, role_rule, role_source = _detect_roles(raw_turns, resolved_bank)
    ticket_fields = _extract_ticket_fields(data, call_path)
    provided_kb_key = ticket_fields["kb_key"]

    def _map_role(spk: str) -> Literal["employee", "customer", "unknown"]:
        norm_spk = spk.strip().lower()
        if norm_spk in _UNKNOWN_LABELS:
            return "unknown"
        if role_source == "from_diarization":
            if norm_spk in _EMPLOYEE_LABELS:
                return "employee"
            return "customer"
        return "employee" if spk == employee_speaker else "customer"

    turns = [
        CallTurn(
            turn_index=idx,
            speaker=str(seg["speaker"]),
            role=_map_role(str(seg["speaker"])),
            start=float(seg["start"]),
            end=float(seg["end"]),
            text=str(seg["text"]),
        )
        for idx, seg in enumerate(raw_turns)
    ]

    unknown_turns = [t for t in turns if t.role == "unknown"]
    unknown_ratio = 0.0
    if unknown_turns:
        unknown_dur = sum(max(0.0, t.end - t.start) for t in unknown_turns)
        total_dur = float(data["duration"]) if data.get("duration") else sum(
            max(0.0, t.end - t.start) for t in turns
        )
        if total_dur > 0:
            unknown_ratio = unknown_dur / total_dur
        warnings.append(
            f"يوجد {len(unknown_turns)} مقاطع لمتحدث غير معروف (unknown) بنسبة {unknown_ratio:.0%} من مدة المكالمة؛ تم استبعادها من الأدلة ومطابقة الحقائق."
        )

    if not any(t.role == "employee" for t in turns):
        warnings.append("لم يتم تحديد أي أدوار للموظف في المكالمة (no employee turns identified).")

    raw_audio_id = data.get("audio_id")
    raw_agent_id = data.get("agent_id")
    return Call(
        call_id=str(raw_audio_id) if raw_audio_id is not None else None,
        employee_id=str(raw_agent_id) if raw_agent_id is not None else None,
        audio_path=data.get("audio_path"),
        duration=data.get("duration"),
        turns=turns,
        employee_speaker=employee_speaker,
        role_rule=role_rule,
        role_source=role_source,
        asr_needs_review=asr_needs_review,
        unknown_speaker_ratio=unknown_ratio,
        provided_kb_key=provided_kb_key,
        provided_category=ticket_fields["category"],
        provided_subcategory=ticket_fields["subcategory"],
        provided_subcategory_id=ticket_fields["subcategory_id"],
        category_source="from_ticket" if provided_kb_key else "guessed",
        warnings=warnings,
    )


def _rank_categories_by_best_chunk(
    query_text: str,
    index: KBIndex,
    k: int,
    allowed_kb_keys: set[str] | None = None,
) -> list[CategoryGuess]:
    if not query_text.strip():
        return []
    hits = index.search(query_text, kb_key=None, k=max(40, k * 5))
    best_by_cat: dict[str, CategoryGuess] = {}
    for h in hits:
        kb_key = h.metadata["kb_key"]
        if kb_key == "GLOBAL":
            continue
        if allowed_kb_keys is not None and kb_key not in allowed_kb_keys:
            continue
        if kb_key not in best_by_cat or h.score > best_by_cat[kb_key].score:
            best_by_cat[kb_key] = CategoryGuess(
                kb_key=kb_key,
                name_ar=str(h.metadata["name_ar"]),
                score=float(h.score),
                top_chunk_id=h.chunk_id,
            )
    ranked = sorted(best_by_cat.values(), key=lambda g: g.score, reverse=True)
    return ranked[:k]


def guess_category(
    call: Call,
    index: KBIndex,
    k: int = 3,
    allowed_kb_keys: set[str] | None = None,
) -> CategoryGuessResult:
    """Guess top-k categories from the first 2 customer turns (and all customer turns)."""
    customer_texts = [t.text for t in call.turns if t.role == "customer"]
    first_two = " ".join(customer_texts[:2])
    all_text = " ".join(customer_texts)
    return CategoryGuessResult(
        first_two_turns=_rank_categories_by_best_chunk(
            first_two, index, k=k, allowed_kb_keys=allowed_kb_keys
        ),
        all_turns=_rank_categories_by_best_chunk(
            all_text, index, k=k, allowed_kb_keys=allowed_kb_keys
        ),
    )


def _score_turns_max_whole_and_window(
    query_vec: np.ndarray,
    emp_turns: list[CallTurn],
    whole_vecs: np.ndarray,
    win_vecs: np.ndarray,
    win_texts: list[str],
    win_turn_idx: list[int],
) -> dict[int, tuple[float, str]]:
    """Score each employee turn as max(whole-turn sim, best-window sim)."""
    whole_scores = whole_vecs @ query_vec
    win_scores = win_vecs @ query_vec

    best_for_turn: dict[int, tuple[float, str]] = {
        emp_i: (float(whole_scores[emp_i]), emp_turns[emp_i].text)
        for emp_i in range(len(emp_turns))
    }
    for win_i, score in enumerate(win_scores):
        emp_i = win_turn_idx[win_i]
        s_val = float(score)
        if s_val > best_for_turn[emp_i][0]:
            best_for_turn[emp_i] = (s_val, win_texts[win_i])
    return best_for_turn


def match_evidence(
    checklist: list[ChecklistItem],
    call: Call,
    embedder: Embedder,
    top_n: int = 2,
    window: int | None = None,
    stride: int | None = None,
) -> list[ChecklistEvidence]:
    """Find top-N similar employee turns (max of whole-turn and word-window) + sub-item top-1."""
    emp_turns = [t for t in call.turns if t.role == "employee"]
    target_items = [c for c in checklist if c.group in {"global_step", "category_step", "forbidden"}]
    if not target_items:
        return []

    active_items = [c for c in target_items if not c.not_applicable_for_category]
    if not emp_turns or not active_items:
        return [ChecklistEvidence(item_id=c.item_id, group=c.group) for c in target_items]

    whole_vecs = l2_normalize(embedder.embed_passages([t.text for t in emp_turns]))
    win_texts: list[str] = []
    win_turn_idx: list[int] = []
    for emp_i, turn in enumerate(emp_turns):
        for w_txt in make_word_windows(turn.text, window=window, stride=stride):
            win_texts.append(w_txt)
            win_turn_idx.append(emp_i)
    win_vecs = l2_normalize(embedder.embed_passages(win_texts))

    out: list[ChecklistEvidence] = []
    for item in target_items:
        if item.not_applicable_for_category:
            out.append(ChecklistEvidence(item_id=item.item_id, group=item.group))
            continue

        q_vec = l2_normalize(embedder.embed_query(item.source_text_ar))
        best_for_turn = _score_turns_max_whole_and_window(
            q_vec, emp_turns, whole_vecs, win_vecs, win_texts, win_turn_idx
        )
        ranked_turns = sorted(
            best_for_turn.items(), key=lambda kv: kv[1][0], reverse=True
        )[:top_n]
        matches = [
            EvidenceMatch(
                turn_index=emp_turns[emp_i].turn_index,
                speaker=emp_turns[emp_i].speaker,
                start=emp_turns[emp_i].start,
                end=emp_turns[emp_i].end,
                text=emp_turns[emp_i].text,
                matched_window=best_win,
                score=best_score,
            )
            for emp_i, (best_score, best_win) in ranked_turns
        ]

        sub_matches: list[SubItemEvidence] = []
        for sub_label in item.sub_items:
            sub_clean = sub_label.removeprefix("بند فرعي: ").strip()
            sub_vec = l2_normalize(embedder.embed_query(sub_clean))
            sub_scores = _score_turns_max_whole_and_window(
                sub_vec, emp_turns, whole_vecs, win_vecs, win_texts, win_turn_idx
            )
            best_emp_i, (best_s, best_w) = max(sub_scores.items(), key=lambda kv: kv[1][0])
            sub_matches.append(
                SubItemEvidence(
                    sub_item_text=sub_label,
                    match=EvidenceMatch(
                        turn_index=emp_turns[best_emp_i].turn_index,
                        speaker=emp_turns[best_emp_i].speaker,
                        start=emp_turns[best_emp_i].start,
                        end=emp_turns[best_emp_i].end,
                        text=emp_turns[best_emp_i].text,
                        matched_window=best_w,
                        score=best_s,
                    ),
                )
            )

        # Union of step-level top-2 and sub_item top-1 turns, deduplicated and sorted by time
        union_by_turn: dict[int, EvidenceMatch] = {}
        for m in matches + [sm.match for sm in sub_matches if sm.match is not None]:
            if m.turn_index not in union_by_turn or m.score > union_by_turn[m.turn_index].score:
                union_by_turn[m.turn_index] = m
        evidence_union = sorted(union_by_turn.values(), key=lambda m: m.start)

        out.append(
            ChecklistEvidence(
                item_id=item.item_id,
                group=item.group,
                matches=matches,
                sub_item_matches=sub_matches,
                evidence_union=evidence_union,
            )
        )
    return out


def match_facts(
    call: Call,
    index: KBIndex,
    selected_kb_key: str | None = None,
    top_n: int = 5,
    window: int | None = None,
    stride: int | None = None,
) -> list[TurnFacts]:
    """For each employee turn, search KB facts across word windows and keep best score per fact."""
    emp_turns = [t for t in call.turns if t.role == "employee"]
    out: list[TurnFacts] = []
    for turn in emp_turns:
        best_by_fact: dict[str, FactMatch] = {}
        for w_txt in make_word_windows(turn.text, window=window, stride=stride):
            hits = index.search(
                w_txt,
                kb_key=None,
                k=max(10, top_n * 2),
                section_types=["fact"],
            )
            for h in hits:
                fid = str(h.metadata["item_id"])
                score = float(h.score)
                if fid not in best_by_fact or score > best_by_fact[fid].score:
                    best_by_fact[fid] = FactMatch(
                        chunk_id=h.chunk_id,
                        item_id=fid,
                        kb_key=str(h.metadata["kb_key"]),
                        name_ar=str(h.metadata["name_ar"]),
                        text=h.text,
                        matched_window=w_txt,
                        score=score,
                        cross_category=(
                            selected_kb_key is not None
                            and h.metadata["kb_key"] != selected_kb_key
                        ),
                    )
        ranked = sorted(best_by_fact.values(), key=lambda m: m.score, reverse=True)[:top_n]
        out.append(
            TurnFacts(
                turn_index=turn.turn_index,
                start=turn.start,
                end=turn.end,
                text=turn.text,
                matches=ranked,
            )
        )
    return out


def _starts_match(actual_start: float, expected_starts: list[float], tol: float = 0.05) -> bool:
    return any(abs(actual_start - exp) <= tol for exp in expected_starts)


def compare_with_expected(
    expected_data: dict[str, Any],
    checklist: list[ChecklistItem],
    evidences: list[ChecklistEvidence],
    turn_facts: list[TurnFacts],
    tol: float = 0.05,
) -> ExpectedSummary:
    """Compare retrieval results against *.expected.json (tolerance ±0.05s)."""
    checklist_ids = {c.item_id for c in checklist}
    checklist_groups = {c.item_id: c.group for c in checklist}
    ev_by_id = {ev.item_id: ev for ev in evidences}

    comparisons: list[ExpectedItemComparison] = []
    total_with_ev = 0
    top1_hits = 0
    top2_hits = 0
    pool_sizes: list[int] = []
    cross_cat_found = 0

    for exp in expected_data.get("items", []):
        iid = str(exp["item_id"])
        exp_status = str(exp.get("expected", ""))
        exp_starts = [float(t) for t in exp.get("evidence_turn_starts", [])]
        reason = exp.get("reason")
        cross_key = exp.get("cross_category")
        is_cross = (iid not in checklist_ids) or bool(cross_key)

        if not exp_starts:
            comparisons.append(
                ExpectedItemComparison(
                    item_id=iid,
                    expected_status=exp_status,
                    status_icon="➖",
                    has_evidence=False,
                    is_cross_category=is_cross,
                    cross_category_key=cross_key,
                    reason=reason or exp_status,
                )
            )
            continue

        total_with_ev += 1
        group = checklist_groups.get(iid, "fact")

        if group == "fact" or iid not in checklist_ids:
            matching_turns = [tf for tf in turn_facts if _starts_match(tf.start, exp_starts, tol)]
            pool_sizes.append(sum(len(tf.matches) for tf in matching_turns) if matching_turns else 0)
            in_top1 = any(
                tf.matches and tf.matches[0].item_id == iid for tf in matching_turns
            )
            in_top2 = any(
                any(m.item_id == iid for m in tf.matches) for tf in matching_turns
            )
            if in_top2 and is_cross:
                cross_cat_found += 1
        else:
            ev = ev_by_id.get(iid)
            matches = ev.matches if ev else []
            in_top1 = bool(matches and _starts_match(matches[0].start, exp_starts, tol))
            pool = ev.evidence_union if (ev and ev.sub_item_matches) else matches[:2]
            pool_sizes.append(len(pool))
            in_top2 = any(_starts_match(m.start, exp_starts, tol) for m in pool)

        if in_top1:
            top1_hits += 1
        if in_top2:
            top2_hits += 1

        comparisons.append(
            ExpectedItemComparison(
                item_id=iid,
                expected_status=exp_status,
                status_icon="✅" if in_top2 else "⚠️",
                found_in_top1=in_top1,
                found_in_top2=in_top2,
                has_evidence=True,
                is_cross_category=is_cross,
                cross_category_key=cross_key,
                reason=reason,
                expected_turn_starts=exp_starts,
            )
        )

    return ExpectedSummary(
        total_with_evidence=total_with_ev,
        found_in_top1=top1_hits,
        found_in_top2=top2_hits,
        avg_pool_size=(sum(pool_sizes) / len(pool_sizes)) if pool_sizes else 0.0,
        cross_category_facts_found=cross_cat_found,
        comparisons=comparisons,
    )


def swap_call_roles(call: Call) -> Call:
    """Swap employee and customer roles on a Call (fallback for speaker_0/speaker_1)."""
    new_turns = [
        t.model_copy(update={"role": "customer" if t.role == "employee" else "employee"})
        for t in call.turns
    ]
    new_emp = next((t.speaker for t in new_turns if t.role == "employee"), call.employee_speaker)
    return call.model_copy(
        update={
            "turns": new_turns,
            "employee_speaker": new_emp,
            "role_rule": f"تم تبديل الأدوار يدوياً (الموظف: {new_emp})",
        }
    )


def evaluate_sample_calls(
    samples_dir: Path,
    index: KBIndex,
    window: int | None = None,
    stride: int | None = None,
) -> dict[str, Any]:
    """Evaluate all sample calls in `samples_dir` that have a matching *.expected.json."""
    from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle
    from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import build_checklist

    embedder = index._get_embedder()
    rows: list[dict[str, Any]] = []
    for exp_path in sorted(samples_dir.glob("*.expected.json")):
        stem = exp_path.name.replace(".expected.json", "")
        call_path = samples_dir / f"{stem}.json"
        if not call_path.exists():
            continue
        with exp_path.open("r", encoding="utf-8") as f:
            expected_data = json.load(f)
        call = load_call(call_path)
        guesses = guess_category(call, index, k=3)
        kb_key = str(expected_data["kb_key"])
        checklist = build_checklist(get_sop_bundle(kb_key))
        evidences = match_evidence(checklist, call, embedder, top_n=2, window=window, stride=stride)
        turn_facts = match_facts(call, index, selected_kb_key=kb_key, top_n=5, window=window, stride=stride)
        summary = compare_with_expected(expected_data, checklist, evidences, turn_facts)

        top1_guess = guesses.first_two_turns[0].kb_key if guesses.first_two_turns else None
        rows.append(
            {
                "call_name": call_path.name,
                "expected_kb_key": kb_key,
                "guessed_kb_key": top1_guess,
                "guess_correct": top1_guess == kb_key,
                "total_with_evidence": summary.total_with_evidence,
                "found_in_top1": summary.found_in_top1,
                "found_in_top2": summary.found_in_top2,
                "avg_pool_size": round(summary.avg_pool_size, 2),
                "top1_rate": (
                    summary.found_in_top1 / summary.total_with_evidence
                    if summary.total_with_evidence
                    else 0.0
                ),
                "top2_rate": (
                    summary.found_in_top2 / summary.total_with_evidence
                    if summary.total_with_evidence
                    else 0.0
                ),
            }
        )

    n = len(rows)
    return {
        "calls": rows,
        "count": n,
        "avg_guess_correct": sum(1 for r in rows if r["guess_correct"]) / n if n else 0.0,
        "avg_top1_rate": sum(r["top1_rate"] for r in rows) / n if n else 0.0,
        "avg_top2_rate": sum(r["top2_rate"] for r in rows) / n if n else 0.0,
    }
