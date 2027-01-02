"""RAQEEB RAG + Checklist Demo App (Streamlit) — retrieval & similarity only, no LLM."""
from __future__ import annotations

import html
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle, list_kb_keys
from ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis import (
    EVIDENCE_DISCLAIMER,
    compare_with_expected,
    evaluate_sample_calls,
    guess_category,
    load_call,
    swap_call_roles,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import build_checklist, render_checklist_for_prompt
from ai.SOP_Compliance_RAG_Agent.semantic_search.chunker import load_kb
from ai.SOP_Compliance_RAG_Agent.semantic_search.config import get_config
from ai.SOP_Compliance_RAG_Agent.semantic_search.eval.eval_retrieval import main as run_eval_cli
from ai.SOP_Compliance_RAG_Agent.semantic_search.index import DEFAULT_CACHE_DIR, KBIndex, build_index, get_index_status
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import prepare_agent_input
from ai.SOP_Compliance_RAG_Agent.semantic_search.taxonomy import list_categories, list_subcategories

EXAMPLE_QUERIES = [
    "كارتي اتسرق",
    "الفلوس ماطلعتش من الماكينة",
    "نسيت الرقم السري",
    "الفايدة على الكريدت كارد كام",
    "عايز أعرف قسط القرض بينزل امتى",
]


def _inject_rtl_css() -> None:
    st.markdown(
        """
        <style>
        .rtl-box { direction: rtl; text-align: right; }
        .turn-emp { background-color: #eef5ff; padding: 10px; border-radius: 8px; margin-bottom: 6px; direction: rtl; text-align: right; }
        .turn-cust { background-color: #f6f7f9; padding: 10px; border-radius: 8px; margin-bottom: 6px; direction: rtl; text-align: right; }
        mark.win-hl { background-color: #fff3a8; padding: 1px 3px; border-radius: 3px; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _get_secret(name: str, default: str = "") -> str:
    val = os.environ.get(name, "")
    if val:
        return val
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return default


def _check_password_gate() -> bool:
    expected_pw = _get_secret("DEMO_PASSWORD")
    if not expected_pw:
        return True
    if st.session_state.get("demo_authed"):
        return True
    pw = st.text_input("أدخل كلمة المرور للدخول", type="password")
    if pw == expected_pw:
        st.session_state["demo_authed"] = True
        st.rerun()
    elif pw:
        st.error("كلمة المرور غير صحيحة")
    return False


def _cache_count() -> int:
    if not DEFAULT_CACHE_DIR.exists():
        return 0
    return len(list(DEFAULT_CACHE_DIR.glob("*.npy")))


@st.cache_resource
def _load_cached_index(index_dir_str: str, chunks_path_str: str) -> KBIndex:
    return KBIndex.load(Path(index_dir_str), chunks_path=Path(chunks_path_str))


def _severity_badge(sev: str | None) -> str:
    mapping = {"critical": "🔴 جسيم", "major": "🟠 متوسط", "minor": "🔵 بسيط"}
    return mapping.get(sev or "", "⚪ معلومة")


def _highlight_window(full_text: str, window_text: str) -> str:
    esc_full = html.escape(full_text)
    esc_win = html.escape(window_text)
    if esc_win and esc_win in esc_full:
        return esc_full.replace(esc_win, f"<mark class='win-hl'>{esc_win}</mark>", 1)
    return f"{esc_full}<br/><small>النافذة: <mark class='win-hl'>{esc_win}</mark></small>"


def main() -> None:
    st.set_page_config(page_title="RAQEEB RAG Demo", layout="wide")
    load_dotenv()
    _inject_rtl_css()

    if not _check_password_gate():
        return

    cfg = get_config()
    st.title("رقيب — عرض استرجاع المعرفة وقائمة التحقق")
    st.caption(
        "RAQEEB RAG & Checklist Demo — Retrieval & similarity only (no LLM, no grading verdict)."
    )

    kb_meta = load_kb(cfg.kb_path)
    kb_version = str(kb_meta.get("kb_version", ""))
    cat_name_by_key = {
        str(c["category_id"]): str(c["name_ar"]) for c in kb_meta.get("categories", [])
    }
    status, idx_meta = get_index_status(cfg.index_dir, cfg.chunks_path)
    api_key_present = bool(_get_secret("DEEPINFRA_API_KEY"))

    with st.sidebar:
        st.header("إعدادات النظام")
        st.write(f"**KB Version:** `{kb_version}`")
        st.write(f"**Backend:** `{cfg.embed_backend}`")
        st.write(f"**Model:** `{cfg.embed_model}`")
        st.write(f"**DEEPINFRA_API_KEY:** {'✅ موجود' if api_key_present else '❌ غير موجود'}")
        st.write(f"**Index Status:** `{status}`")
        if idx_meta:
            st.caption(f"Chunks: {idx_meta.get('chunk_count')} | Dim: {idx_meta.get('dim')}")

        if st.button("إعادة بناء الفهرس"):
            before = _cache_count()
            with st.spinner("جاري بناء الفهرس..."):
                build_index(cfg.chunks_path, cfg.index_dir)
                _load_cached_index.clear()
            after = _cache_count()
            st.success(f"تم بناء الفهرس. نصوص جديدة مُضمّنة: {after - before}")
            st.rerun()

        st.divider()
        st.subheader("إعدادات المعالجة")
        st.caption("Pipeline settings from ai/SOP_Compliance_RAG_Agent/semantic_search/config.py")
        st.write(f"**Window size:** `{cfg.window_size}` words | **Stride:** `{cfg.window_stride}` words")
        st.write(f"**Evidence top-N:** `{cfg.evidence_top_n}` | **Facts top-N:** `{cfg.facts_top_n}`")

    index: KBIndex | None = None
    if status == "built":
        try:
            index = _load_cached_index(str(cfg.index_dir), str(cfg.chunks_path))
        except Exception as exc:
            st.sidebar.error(f"تعذر تحميل الفهرس: {exc}")

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "🔍 بحث في قاعدة المعرفة",
            "📋 قائمة التحقق لكل فئة",
            "🎧 تجربة مكالمة",
            "📊 نتائج تقييم الاسترجاع",
        ]
    )

    # ---------------- TAB 1: KB SEARCH ----------------
    with tab1:
        st.subheader("بحث دلالي في قاعدة المعرفة")
        cols = st.columns(len(EXAMPLE_QUERIES))
        for col, ex in zip(cols, EXAMPLE_QUERIES):
            if col.button(ex, key=f"ex_{ex}"):
                st.session_state["tab1_query"] = ex

        query = st.text_input("اكتب سؤالك بالعامية أو الفصحى:", key="tab1_query")
        c1, c2, c3 = st.columns(3)
        cat_filter = c1.selectbox("تصفية بالفئة (اختياري)", ["الكل"] + list_kb_keys(cfg.kb_path))
        sec_filter = c2.multiselect(
            "نوع البند (اختياري)",
            ["global_step", "global_pitfall", "required_step", "fact", "pitfall", "override"],
        )
        top_k = c3.slider("عدد النتائج", min_value=1, max_value=15, value=5)

        if query.strip():
            if index is None:
                st.warning("الفهرس غير مبني أو قديم. اضغط إعادة بناء الفهرس من الشريط الجانبي.")
            else:
                before = _cache_count()
                routed = index.search(query, kb_key=None, k=10)
                routed_cat = next((h for h in routed if h.metadata["kb_key"] != "GLOBAL"), None)
                if routed_cat:
                    st.info(
                        f"**الفئة المُرجّحة:** <span dir='auto'>`{routed_cat.metadata['kb_key']}`</span> "
                        f"({routed_cat.metadata['name_ar']}) — `{routed_cat.score:.3f}`",
                    )
                hits = index.search(
                    query,
                    kb_key=None if cat_filter == "الكل" else cat_filter,
                    k=top_k,
                    section_types=sec_filter or None,
                )
                after = _cache_count()
                st.caption(f"نصوص جديدة مُضمّنة: {after - before}")
                for h in hits:
                    sev = _severity_badge(h.metadata.get("severity"))
                    st.markdown(
                        f"<div class='rtl-box' dir='auto'><b>[{h.score:.3f}] {h.chunk_id}</b> | "
                        f"{h.metadata['name_ar']} | {h.metadata['section_type']} | {sev}<br/>"
                        f"{h.text}<br/><small>{h.metadata.get('source_ref')}</small></div><hr/>",
                        unsafe_allow_html=True,
                    )

    # ---------------- TAB 2: CHECKLIST ----------------
    with tab2:
        st.subheader("قائمة التحقق المعتمدة لكل فئة")
        sel_key = st.selectbox("اختر الفئة", list_kb_keys(cfg.kb_path), key="tab2_key")
        bundle = get_sop_bundle(sel_key, cfg.kb_path)
        checklist = build_checklist(bundle)

        group_titles = [
            ("global_step", "الخطوات العامة", "Global Steps"),
            ("category_step", "خطوات الفئة", "Category Steps"),
            ("fact", "الحقائق والسياسات", "Facts"),
            ("forbidden", "المحظورات والمخالفات", "Forbidden"),
        ]
        for grp, title_ar, title_en in group_titles:
            grp_items = [c for c in checklist if c.group == grp]
            if not grp_items:
                continue
            st.markdown(f"### {title_ar}")
            st.caption(title_en)
            for item in grp_items:
                sev = _severity_badge(item.severity)
                allowed_badges = " ".join(f"`{s}`" for s in item.allowed_statuses)
                type_badge = f"`{item.answer_type}`"
                if item.not_applicable_for_category:
                    st.markdown(
                        f"<div class='rtl-box' dir='auto'>➖ <b>{item.item_id}</b> ({sev}) — "
                        f"<i>{item.note_ar}</i> ({type_badge}, <code>{item.fixed_status}</code>): "
                        f"{item.source_text_ar}</div>",
                        unsafe_allow_html=True,
                    )
                    continue
                lines = [
                    f"<b>{item.item_id}</b> ({sev}) | نوع الإجابة: <code>{item.answer_type}</code> | السليمة: <code>{item.compliant_status}</code>",
                    item.question_ar,
                    f"<small>الإجابات المسموحة: {', '.join(item.allowed_statuses)}</small>",
                ]
                if item.condition_ar:
                    lines.append(f"<small>📌 {item.condition_ar}</small>")
                for sub in item.sub_items:
                    lines.append(f"&nbsp;&nbsp;☐ {sub}")
                for alt in item.alternatives:
                    lines.append(f"&nbsp;&nbsp;🔹 {alt}")
                if item.override_note:
                    lines.append(f"&nbsp;&nbsp;⚠️ <b>استثناء:</b> {item.override_note}")
                for exc in item.exception_notes:
                    lines.append(f"&nbsp;&nbsp;ℹ️ {exc}")
                st.markdown(
                    "<div class='rtl-box' dir='auto'>" + "<br/>".join(lines) + "</div><hr/>",
                    unsafe_allow_html=True,
                )

        with st.expander("النص الخام المُرسل للنموذج المقيم"):
            st.caption("render_checklist_for_prompt()")
            st.code(render_checklist_for_prompt(checklist, bundle=bundle), language="text")

    # ---------------- TAB 3: CALL DEMO ----------------
    with tab3:
        st.subheader("تجربة تحليل مكالمة")
        st.caption("AgentInput Pipeline — Retrieval & Similarity Only")
        sample_files = sorted(cfg.samples_dir.glob("*.json"))
        sample_calls = [
            p
            for p in sample_files
            if not p.name.endswith(".expected.json") and not p.name.endswith(".ticket.json")
        ]
        source_mode = st.radio("مصدر المكالمة", ["اختيار عينة جاهزة", "رفع ملف JSON"], horizontal=True)

        raw_call_input: Path | dict[str, Any] | None = None
        expected_data: dict[str, Any] | None = None
        if source_mode == "اختيار عينة جاهزة" and sample_calls:
            chosen_path = st.selectbox("العينة", sample_calls, format_func=lambda p: p.name)
            raw_call_input = chosen_path
            exp_path = chosen_path.with_suffix(".expected.json")
            if not exp_path.exists():
                exp_path = chosen_path.parent / f"{chosen_path.name.split('.')[0]}.expected.json"
            if exp_path.exists():
                expected_data = json.loads(exp_path.read_text(encoding="utf-8"))
        elif source_mode == "رفع ملف JSON":
            uploaded = st.file_uploader("ارفع ملف المكالمة", type=["json"])
            if uploaded is not None:
                raw_call_input = json.loads(uploaded.read().decode("utf-8"))

        if raw_call_input is not None:
            call_obj = load_call(raw_call_input, kb_path=cfg.kb_path)
            for w in call_obj.warnings:
                st.warning(w)

            role_src_label = "from diarization" if call_obj.role_source == "from_diarization" else "bank-name rule"
            swap_disabled = call_obj.role_source == "from_diarization"
            c_role, c_swap = st.columns([3, 1])
            c_role.info(f"**تحديد الأدوار** (`{role_src_label}`): {call_obj.role_rule}")
            swap_roles = c_swap.checkbox("تبديل الأدوار", disabled=swap_disabled)
            if swap_roles and not swap_disabled:
                call_obj = swap_call_roles(call_obj)

            with st.expander("نص المكالمة", expanded=True):
                for t in call_obj.turns:
                    if t.role == "employee":
                        cls, label = "turn-emp", "🎧 الموظف"
                    elif t.role == "customer":
                        cls, label = "turn-cust", "👤 العميل"
                    else:
                        cls, label = "turn-cust", "❓ غير معروف"
                    st.markdown(
                        f"<div class='{cls}' dir='auto'><b>{label}</b> ({t.speaker}) "
                        f"[{t.start:.2f}s – {t.end:.2f}s]<br/>{html.escape(t.text)}</div>",
                        unsafe_allow_html=True,
                    )

            if index is None:
                st.warning("الفهرس غير مبني أو قديم. اضغط إعادة بناء الفهرس من الشريط الجانبي.")
            else:
                before = _cache_count()
                pre_guesses = guess_category(call_obj, index, k=3)
                cats = list_categories()
                default_cat_idx = (
                    cats.index(call_obj.provided_category)
                    if call_obj.provided_category in cats
                    else 0
                )

                col_g, col_sel = st.columns(2)
                with col_g:
                    st.markdown("**تخمين الفئة (أول دورين للعميل):**")
                    for g in pre_guesses.first_two_turns:
                        st.write(f"- `{g.kb_key}` ({g.name_ar}): `{g.score:.3f}`")
                with col_sel:
                    sel_cat = st.selectbox("الفئة الرئيسية (Category) *", cats, index=default_cat_idx)
                    sub_entries = list_subcategories(sel_cat)
                    sub_options = [
                        f"{e.subcategory_name_ar} ({e.subcategory_name})" for e in sub_entries
                    ]
                    default_sub_idx = 0
                    if call_obj.provided_subcategory:
                        for i, e in enumerate(sub_entries):
                            if call_obj.provided_subcategory in (
                                e.subcategory_name,
                                e.subcategory_name_ar,
                            ):
                                default_sub_idx = i
                                break
                    sel_sub_label = st.selectbox(
                        "الفئة الفرعية (Subcategory) *", sub_options, index=default_sub_idx
                    )
                    sel_sub = sub_entries[sub_options.index(sel_sub_label)].subcategory_name

                agent_input = prepare_agent_input(
                    raw_call_input,
                    category=sel_cat,
                    subcategory=sel_sub,
                    call_obj=call_obj,
                    index=index,
                    config=cfg,
                )
                after = _cache_count()

                for w in agent_input.warnings:
                    if w not in call_obj.warnings:
                        st.warning(w)

                review_badge = "⚠️ يحتاج مراجعة (needs_review)" if agent_input.needs_review else "✅ مؤكد"
                st.caption(
                    f"الفئة المحلولة: `{agent_input.kb_key}` | المصدر: `{agent_input.category_source}` | "
                    f"الحالة: {review_badge} | نصوص جديدة مُضمّنة: {after - before}"
                )
                if agent_input.category_check:
                    if agent_input.category_check.startswith("matches the ticket"):
                        st.success(agent_input.category_check)
                    else:
                        st.warning(agent_input.category_check)

                st.download_button(
                    label="⬇️ Download AgentInput JSON",
                    data=agent_input.model_dump_json(indent=2),
                    file_name="agent_input.json",
                    mime="application/json",
                )

                # Evaluation section (separate from AgentInput)
                summary = None
                if expected_data is not None:
                    st.markdown("### تقييم الاسترجاع مقابل الملف المتوقع")
                    st.caption("Evaluation Only — separate from AgentInput")
                    summary = compare_with_expected(
                        expected_data,
                        agent_input.checklist,
                        agent_input.evidence_candidates,
                        agent_input.fact_matches,
                        tol=cfg.timestamp_tolerance_s,
                    )
                    st.success(
                        f"**{summary.found_in_top2} of {summary.total_with_evidence} in pool "
                        f"(avg pool {summary.avg_pool_size:.1f} turns), "
                        f"{summary.found_in_top1} of {summary.total_with_evidence} at top-1** "
                        f"| Cross-category facts found: {summary.cross_category_facts_found}"
                    )

                st.info(f"ℹ️ {EVIDENCE_DISCLAIMER}")

                # Checklist + Evidence cards (steps, forbidden, AND facts)
                st.markdown("### مطابقة بنود قائمة التحقق مع كلام الموظف")
                ev_by_id = {e.item_id: e for e in agent_input.evidence_candidates}
                comp_by_id = {c.item_id: c for c in summary.comparisons} if summary else {}

                for item in agent_input.checklist:
                    sev = _severity_badge(item.severity)
                    comp = comp_by_id.get(item.item_id)
                    icon_prefix = f"{comp.status_icon} " if comp else ""
                    q_text = (
                        f"[{item.note_ar}] {item.source_text_ar}"
                        if item.not_applicable_for_category
                        else item.question_ar
                    )
                    header = f"{icon_prefix}{item.item_id} | {sev} | {q_text}"

                    with st.expander(header, expanded=False):
                        st.markdown(
                            f"<div class='rtl-box' dir='auto'><b>السؤال:</b> {html.escape(q_text)}</div>",
                            unsafe_allow_html=True,
                        )
                        if item.condition_ar:
                            st.markdown(
                                f"<div class='rtl-box' dir='auto'>📌 {html.escape(item.condition_ar)}</div>",
                                unsafe_allow_html=True,
                            )
                        if item.override_note:
                            st.markdown(
                                f"<div class='rtl-box' dir='auto'>⚠️ <b>استثناء:</b> {html.escape(item.override_note)}</div>",
                                unsafe_allow_html=True,
                            )
                        for exc in item.exception_notes:
                            st.markdown(
                                f"<div class='rtl-box' dir='auto'>ℹ️ {html.escape(exc)}</div>",
                                unsafe_allow_html=True,
                            )
                        if comp and comp.reason:
                            st.caption(f"Expected note: {comp.reason}")

                        if item.not_applicable_for_category:
                            continue

                        if item.group == "fact":
                            fact_turns = [
                                (tf, m)
                                for tf in agent_input.fact_matches
                                for m in tf.matches
                                if m.item_id == item.item_id
                            ]
                            if not fact_turns:
                                st.caption("لم يظهر هذا البند ضمن أعلى الحقائق المطابقة لأدوار الموظف.")
                            for tf, m in fact_turns:
                                hl = _highlight_window(tf.text, m.matched_window)
                                st.markdown(
                                    f"<div class='turn-emp' dir='auto'><b>[{tf.start:.2f}s–{tf.end:.2f}s | score: {m.score:.3f}]</b><br/>{hl}</div>",
                                    unsafe_allow_html=True,
                                )
                        else:
                            ev = ev_by_id.get(item.item_id)
                            if ev and ev.matches:
                                st.markdown("**أقرب جمل الموظف (ليست حكماً):**")
                                for m in ev.matches:
                                    hl = _highlight_window(m.text, m.matched_window)
                                    st.markdown(
                                        f"<div class='turn-emp' dir='auto'><b>[{m.start:.2f}s–{m.end:.2f}s | score: {m.score:.3f}]</b><br/>{hl}</div>",
                                        unsafe_allow_html=True,
                                    )
                            if ev and ev.sub_item_matches:
                                st.markdown("**البنود الفرعية:**")
                                for sm in ev.sub_item_matches:
                                    if sm.match:
                                        hl = _highlight_window(sm.match.text, sm.match.matched_window)
                                        st.markdown(
                                            f"<div class='rtl-box' dir='auto'>☐ <b>{html.escape(sm.sub_item_text)}</b> "
                                            f"— [{sm.match.start:.2f}s–{sm.match.end:.2f}s | score: {sm.match.score:.3f}]<br/>{hl}</div>",
                                            unsafe_allow_html=True,
                                        )

                if summary:
                    cross_comps = [c for c in summary.comparisons if c.is_cross_category]
                    if cross_comps:
                        st.markdown("### حقائق من فئات أخرى")
                        st.caption("Cross-category facts from evaluation")
                        for comp in cross_comps:
                            hits = [
                                (tf, m)
                                for tf in agent_input.fact_matches
                                for m in tf.matches
                                if m.item_id == comp.item_id
                            ]
                            header = (
                                f"{comp.status_icon} {comp.item_id} | "
                                f"{comp.cross_category_key} | {comp.reason or comp.expected_status}"
                            )
                            with st.expander(header, expanded=True):
                                for tf, m in hits:
                                    hl = _highlight_window(tf.text, m.matched_window)
                                    st.markdown(
                                        f"<div class='turn-emp' dir='auto'><b>[{tf.start:.2f}s–{tf.end:.2f}s | score: {m.score:.3f}]</b><br/>{hl}</div>",
                                        unsafe_allow_html=True,
                                    )

                st.markdown("### الحقائق التي ذكرها الموظف عبر كامل قاعدة المعرفة")
                for tf in agent_input.fact_matches:
                    with st.expander(f"[{tf.start:.2f}s–{tf.end:.2f}s] {tf.text}"):
                        for m in tf.matches:
                            tag = f"🔀 فئة أخرى ({m.kb_key})" if m.cross_category else f"📌 {m.kb_key}"
                            st.markdown(
                                f"<div class='rtl-box' dir='auto'><b>[{m.score:.3f}] {m.item_id}</b> ({tag}): {html.escape(m.text)}<br/>"
                                f"<small>النافذة المطابقة: <mark class='win-hl'>{html.escape(m.matched_window)}</mark></small></div><hr/>",
                                unsafe_allow_html=True,
                            )

    # ---------------- TAB 4: EVAL RESULTS ----------------
    with tab4:
        st.subheader("نتائج تقييم الاسترجاع")
        if st.button("إعادة تشغيل التقييم"):
            before = _cache_count()
            with st.spinner("جاري تشغيل التقييم..."):
                run_eval_cli()
            after = _cache_count()
            st.success(f"تم تحديث النتائج. نصوص جديدة مُضمّنة: {after - before}")

        if not cfg.results_path.exists():
            st.warning("ملف نتائج التقييم غير موجود بعد (`ai/SOP_Compliance_RAG_Agent/semantic_search/eval/results.json`).")
        else:
            res = json.loads(cfg.results_path.read_text(encoding="utf-8"))
            st.write(f"**Model:** `{res.get('model')}` | **KB Version:** `{kb_version}`")
            st.info(
                "**ملاحظة:** مجموعة التقييم اصطناعية (`n=42` في `test`؛ أي خطأ واحد يساوي ~2.4 نقطة مئوية). "
                "R@3 = نسبة وجود الإجابة الصحيحة في أول 3 نتائج، MRR = متوسط مقلوب الترتيب، "
                "Route@1 = دقة توجيه الفئة من النتيجة الأولى، Maj@5 = تصويت الأغلبية من أول 5 نتائج."
            )

            abl_rows = []
            for var in ("A", "B", "C"):
                for sp in ("dev", "test"):
                    ov = res["ablation"][var][sp]["overall"]
                    abl_rows.append(
                        {
                            "Variant": var,
                            "Split": sp,
                            "n": ov["n"],
                            "R@1": round(ov["r1"], 3),
                            "R@3": round(ov["r3"], 3),
                            "R@5": round(ov["r5"], 3),
                            "MRR": round(ov["mrr"], 3),
                            "Route@1": round(ov["top1"], 3),
                            "Maj@5": round(ov["maj5"], 3),
                        }
                    )
            st.markdown("### مقارنة صيغ التقطيع")
            st.caption("Ablation A / B / C")
            st.dataframe(pd.DataFrame(abl_rows), width="stretch", hide_index=True)

            st.markdown("### الأداء حسب الفئة")
            st.caption("Variant C — Test")
            per_cat = res["ablation"]["C"]["test"]["per_category"]
            cat_rows = [
                {
                    "category_label": f"{cat_name_by_key.get(k, k)} ({k})",
                    "kb_key": k,
                    "n": v["n"],
                    "R@3": round(v["r3"], 3),
                    "R@3 Target (>=0.90)": "✅" if v["r3"] >= cfg.target_r3 else "⚠️",
                    "Route@1": round(v["top1"], 3),
                    "Route@1 Target (>=0.80)": "✅" if v["top1"] >= cfg.target_route1 else "⚠️",
                    "MRR": round(v["mrr"], 3),
                }
                for k, v in per_cat.items()
            ]
            cat_df = pd.DataFrame(cat_rows)
            st.dataframe(cat_df.drop(columns=["category_label"]), width="stretch", hide_index=True)

            st.vega_lite_chart(
                cat_df,
                {
                    "mark": "bar",
                    "height": 420,
                    "encoding": {
                        "y": {
                            "field": "category_label",
                            "type": "nominal",
                            "sort": "-x",
                            "title": None,
                            "axis": {"labelLimit": 400},
                        },
                        "x": {
                            "field": "Route@1",
                            "type": "quantitative",
                            "scale": {"domain": [0, 1]},
                        },
                        "tooltip": [
                            {"field": "category_label", "type": "nominal"},
                            {"field": "Route@1", "type": "quantitative"},
                            {"field": "R@3", "type": "quantitative"},
                        ],
                    },
                },
                width="stretch",
            )

            st.markdown("### أسوأ 10 إخفاقات")
            st.caption("Variant C")
            recs = res["ablation"]["C"]["test"]["records"] + res["ablation"]["C"]["dev"]["records"]
            fails = sorted(
                [x for x in recs if x["r3"] < 1.0 or x["top1_ok"] < 1.0],
                key=lambda x: (x["r3"], x["top1_ok"], x["mrr"]),
            )[:10]
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "qid": f["qid"],
                            "split": f["split"],
                            "kb_key": f["kb_key"],
                            "query": f["query"],
                            "expected": ", ".join(f["expected_ids"]),
                            "retrieved_top3": ", ".join(f["top3_retrieved"]),
                            "routed_top1": f["top1_routed_cat"],
                        }
                        for f in fails
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

        if index is not None:
            st.markdown("### نتائج المكالمات الحقيقية")
            st.caption("Real Sample Calls")
            real_agg = evaluate_sample_calls(
                cfg.samples_dir, index, window=cfg.window_size, stride=cfg.window_stride
            )
            if real_agg["count"] > 0:
                avg_pool = sum(r["avg_pool_size"] for r in real_agg["calls"]) / real_agg["count"]
                st.write(
                    f"**عدد المكالمات:** {real_agg['count']} | "
                    f"**دقة تخمين الفئة:** {real_agg['avg_guess_correct']*100:.0f}% | "
                    f"**in pool:** {real_agg['avg_top2_rate']*100:.0f}% (avg pool {avg_pool:.1f} turns) | "
                    f"**at top-1:** {real_agg['avg_top1_rate']*100:.0f}%"
                )
                formatted_calls = [
                    {
                        "call": r["call_name"],
                        "expected_kb_key": r["expected_kb_key"],
                        "guessed_kb_key": r["guessed_kb_key"],
                        "guess_correct": "✅" if r["guess_correct"] else "❌",
                        "evidence": (
                            f"{r['found_in_top2']} of {r['total_with_evidence']} in pool "
                            f"(avg pool {r['avg_pool_size']:.1f} turns), "
                            f"{r['found_in_top1']} of {r['total_with_evidence']} at top-1"
                        ),
                    }
                    for r in real_agg["calls"]
                ]
                st.dataframe(pd.DataFrame(formatted_calls), width="stretch", hide_index=True)


if __name__ == "__main__":
    main()
