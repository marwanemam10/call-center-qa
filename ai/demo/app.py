"""RAQEEB RAG + Checklist Demo App (Streamlit) — retrieval & similarity only, no LLM."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from ai.rag.bundle import get_sop_bundle, list_kb_keys
from ai.rag.call_analysis import (
    EVIDENCE_DISCLAIMER,
    compare_with_expected,
    evaluate_sample_calls,
    guess_category,
    load_call,
    swap_call_roles,
)
from ai.rag.checklist import build_checklist, render_checklist_for_prompt
from ai.rag.chunker import load_kb
from ai.rag.config import get_config
from ai.rag.eval.eval_retrieval import main as run_eval_cli
from ai.rag.index import DEFAULT_CACHE_DIR, KBIndex, build_index, get_index_status
from ai.rag.pipeline import prepare_agent_input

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
    pw = st.text_input("أدخل كلمة المرور للدخول (Demo Password)", type="password")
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


def main() -> None:
    st.set_page_config(page_title="RAQEEB RAG Demo", layout="wide")
    load_dotenv()
    _inject_rtl_css()

    if not _check_password_gate():
        return

    cfg = get_config()
    st.title("RAQEEB — RAG & Checklist Demo")
    st.caption(
        "عرض استرجاع المعرفة والـ Checklist فقط (بدون LLM، وبدون إصدار أحكام). "
        "Retrieval & similarity only — not a grading verdict."
    )

    kb_meta = load_kb(cfg.kb_path)
    kb_version = str(kb_meta.get("kb_version", ""))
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

        if st.button("إعادة بناء الفهرس (Rebuild Index)"):
            before = _cache_count()
            with st.spinner("جاري بناء الفهرس..."):
                build_index(cfg.chunks_path, cfg.index_dir)
                _load_cached_index.clear()
            after = _cache_count()
            st.success(f"تم بناء الفهرس. نصوص جديدة مُضمّنة: {after - before}")
            st.rerun()

        st.divider()
        st.subheader("إعدادات Pipeline (من config.py)")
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
            "📋 الـ Checklist لكل فئة",
            "🎧 تجربة مكالمة",
            "📊 نتائج تقييم الـ RAG",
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
        top_k = c3.slider("عدد النتائج (top-k)", min_value=1, max_value=15, value=5)

        if query.strip():
            if index is None:
                st.warning("الفهرس غير مبني أو قديم. اضغط Rebuild Index من الشريط الجانبي.")
            else:
                before = _cache_count()
                routed = index.search(query, kb_key=None, k=10)
                routed_cat = next((h for h in routed if h.metadata["kb_key"] != "GLOBAL"), None)
                if routed_cat:
                    st.info(
                        f"**الفئة المُرجّحة (Top-1 Routing):** `{routed_cat.metadata['kb_key']}` "
                        f"({routed_cat.metadata['name_ar']}) — score: `{routed_cat.score:.3f}`"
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
                        f"<div class='rtl-box'><b>[{h.score:.3f}] {h.chunk_id}</b> | "
                        f"{h.metadata['name_ar']} | {h.metadata['section_type']} | {sev}<br/>"
                        f"{h.text}<br/><small>{h.metadata.get('source_ref')}</small></div><hr/>",
                        unsafe_allow_html=True,
                    )

    # ---------------- TAB 2: CHECKLIST ----------------
    with tab2:
        st.subheader("الـ Checklist المعتمد لكل فئة")
        sel_key = st.selectbox("اختر الفئة (kb_key)", list_kb_keys(cfg.kb_path), key="tab2_key")
        bundle = get_sop_bundle(sel_key, cfg.kb_path)
        checklist = build_checklist(bundle)

        group_titles = {
            "global_step": "الخطوات العامة (Global Steps)",
            "category_step": "خطوات الفئة (Category Steps)",
            "fact": "الحقائق والسياسات (Facts)",
            "forbidden": "المحظورات (Forbidden)",
        }
        for grp, title in group_titles.items():
            grp_items = [c for c in checklist if c.group == grp]
            if not grp_items:
                continue
            st.markdown(f"### {title}")
            for item in grp_items:
                sev = _severity_badge(item.severity)
                if item.not_applicable_for_category:
                    st.markdown(
                        f"<div class='rtl-box'>➖ <b>{item.item_id}</b> ({sev}) — "
                        f"<i>{item.note_ar}</i>: {item.source_text_ar}</div>",
                        unsafe_allow_html=True,
                    )
                    continue
                lines = [f"<b>{item.item_id}</b> ({sev}): {item.question_ar}"]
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
                    "<div class='rtl-box'>" + "<br/>".join(lines) + "</div><hr/>",
                    unsafe_allow_html=True,
                )

        with st.expander("النص الخام المُرسل لـ Agent 1 (render_checklist_for_prompt)"):
            st.code(render_checklist_for_prompt(checklist, bundle=bundle), language="text")

    # ---------------- TAB 3: CALL DEMO ----------------
    with tab3:
        st.subheader("تجربة تحليل مكالمة (AgentInput Pipeline)")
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
            if exp_path.exists():
                expected_data = json.loads(exp_path.read_text(encoding="utf-8"))
        elif source_mode == "رفع ملف JSON":
            uploaded = st.file_uploader("ارفع ملف JSON للمكالمة", type=["json"])
            if uploaded is not None:
                raw_call_input = json.loads(uploaded.read().decode("utf-8"))

        if raw_call_input is not None:
            call_obj = load_call(raw_call_input, kb_path=cfg.kb_path)
            for w in call_obj.warnings:
                st.warning(w)

            role_src_label = "from diarization" if call_obj.role_source == "from_diarization" else "bank-name rule"
            swap_disabled = call_obj.role_source == "from_diarization"
            c_role, c_swap = st.columns([3, 1])
            c_role.info(f"**تحديد الأدوار ({role_src_label}):** {call_obj.role_rule}")
            swap_roles = c_swap.checkbox("تبديل الأدوار (Swap)", disabled=swap_disabled)
            if swap_roles and not swap_disabled:
                call_obj = swap_call_roles(call_obj)

            with st.expander("نص المكالمة (Transcript)", expanded=True):
                for t in call_obj.turns:
                    cls = "turn-emp" if t.role == "employee" else "turn-cust"
                    label = "🎧 الموظف" if t.role == "employee" else "👤 العميل"
                    st.markdown(
                        f"<div class='{cls}'><b>{label}</b> ({t.speaker}) "
                        f"[{t.start:.2f}s – {t.end:.2f}s]<br/>{t.text}</div>",
                        unsafe_allow_html=True,
                    )

            if index is None:
                st.warning("الفهرس غير مبني أو قديم. اضغط Rebuild Index من الشريط الجانبي.")
            else:
                before = _cache_count()
                all_keys = list_kb_keys(cfg.kb_path)
                pre_guesses = guess_category(call_obj, index, k=3)
                top1_pre = pre_guesses.first_two_turns[0] if pre_guesses.first_two_turns else None
                default_key = (
                    call_obj.provided_kb_key
                    or (expected_data["kb_key"] if expected_data else None)
                    or (top1_pre.kb_key if top1_pre else all_keys[0])
                )

                col_g, col_sel = st.columns(2)
                with col_g:
                    st.markdown("**تخمين الفئة (أول دورين للعميل):**")
                    for g in pre_guesses.first_two_turns:
                        st.write(f"- `{g.kb_key}` ({g.name_ar}): `{g.score:.3f}`")
                with col_sel:
                    selected_key = st.selectbox(
                        "الفئة المعتمدة",
                        all_keys,
                        index=all_keys.index(default_key) if default_key in all_keys else 0,
                    )

                agent_input = prepare_agent_input(
                    raw_call_input,
                    kb_key=selected_key,
                    call_obj=call_obj,
                    index=index,
                    config=cfg,
                )
                after = _cache_count()

                cat_src_label = "from the ticket" if agent_input.category_source == "from_ticket" else "guessed"
                st.caption(
                    f"مصدر الفئة: `{cat_src_label}` | نصوص جديدة مُضمّنة: {after - before}"
                )
                if agent_input.category_check:
                    if agent_input.category_check == "matches the ticket":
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
                    st.markdown("### تقييم الاسترجاع مقابل الملف المتوقع (Evaluation Only)")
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

                # Checklist + Evidence table from AgentInput
                st.markdown("### مطابقة بنود الـ Checklist مع كلام الموظف")
                ev_by_id = {e.item_id: e for e in agent_input.evidence_candidates}
                comp_by_id = {c.item_id: c for c in summary.comparisons} if summary else {}

                table_rows = []
                for item in agent_input.checklist:
                    if item.group == "fact":
                        continue
                    ev = ev_by_id.get(item.item_id)
                    matches_parts = [
                        f"[{m.start:.2f}s | {m.score:.3f}] {m.matched_window}"
                        for m in (ev.matches if ev else [])
                    ]
                    if ev and ev.sub_item_matches:
                        for sm in ev.sub_item_matches:
                            if sm.match:
                                matches_parts.append(
                                    f"({sm.sub_item_text}: [{sm.match.start:.2f}s | {sm.match.score:.3f}])"
                                )
                    row = {
                        "ID": item.item_id,
                        "الخطورة": item.severity or "",
                        "السؤال": item.note_ar if item.not_applicable_for_category else item.question_ar,
                        "الشرط": item.condition_ar or "",
                        "أقرب جمل الموظف (ليست حكماً)": " | ".join(matches_parts),
                    }
                    if summary:
                        comp = comp_by_id.get(item.item_id)
                        row["مقارنة بالمتوقع (Eval)"] = (
                            f"{comp.status_icon} {comp.reason or comp.expected_status}" if comp else "➖"
                        )
                    table_rows.append(row)

                if summary:
                    for comp in summary.comparisons:
                        if comp.is_cross_category:
                            tf_hits = [
                                f"[{tf.start:.2f}s | {m.score:.3f}] {m.matched_window}"
                                for tf in agent_input.fact_matches
                                for m in tf.matches
                                if m.item_id == comp.item_id
                            ]
                            table_rows.append(
                                {
                                    "ID": f"{comp.item_id} (cross-category: {comp.cross_category_key})",
                                    "الخطورة": "fact",
                                    "السؤال": "حقيقة من فئة أخرى مذكورة في المكالمة",
                                    "الشرط": "",
                                    "أقرب جمل الموظف (ليست حكماً)": " | ".join(tf_hits),
                                    "مقارنة بالمتوقع (Eval)": f"{comp.status_icon} {comp.reason or comp.expected_status}",
                                }
                            )

                st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

                st.markdown("### الحقائق التي ذكرها الموظف (بحث عبر كامل الـ KB)")
                for tf in agent_input.fact_matches:
                    with st.expander(f"دور الموظف [{tf.start:.2f}s]: {tf.text[:80]}..."):
                        for m in tf.matches:
                            tag = f"🔀 Cross-category ({m.kb_key})" if m.cross_category else f"📌 {m.kb_key}"
                            st.write(f"- **[{m.score:.3f}] {m.item_id}** ({tag}): {m.text}")
                            st.caption(f"النافذة المطابقة: {m.matched_window}")

    # ---------------- TAB 4: EVAL RESULTS ----------------
    with tab4:
        st.subheader("نتائج تقييم الـ RAG")
        if st.button("إعادة تشغيل التقييم (Re-run evaluation)"):
            before = _cache_count()
            with st.spinner("جاري تشغيل التقييم..."):
                run_eval_cli()
            after = _cache_count()
            st.success(f"تم تحديث النتائج. نصوص جديدة مُضمّنة: {after - before}")

        if not cfg.results_path.exists():
            st.warning("ملف نتائج التقييم غير موجود بعد (`ai/rag/eval/results.json`).")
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
            st.markdown("### مقارنة صيغ التقطيع (Ablation A / B / C)")
            st.dataframe(pd.DataFrame(abl_rows), use_container_width=True, hide_index=True)

            st.markdown("### الأداء حسب الفئة (Variant C — Test)")
            per_cat = res["ablation"]["C"]["test"]["per_category"]
            cat_rows = [
                {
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
            st.dataframe(cat_df, use_container_width=True, hide_index=True)
            st.bar_chart(cat_df.set_index("kb_key")["Route@1"])

            st.markdown("### أسوأ 10 إخفاقات (Variant C)")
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
                use_container_width=True,
                hide_index=True,
            )

        if index is not None:
            st.markdown("### نتائج المكالمات الحقيقية (Real Sample Calls)")
            real_agg = evaluate_sample_calls(
                cfg.samples_dir, index, window=cfg.window_size, stride=cfg.window_stride
            )
            if real_agg["count"] > 0:
                st.write(
                    f"**عدد المكالمات:** {real_agg['count']} | "
                    f"**دقة تخمين الفئة:** {real_agg['avg_guess_correct']*100:.0f}% | "
                    f"**متوسط Top-1:** {real_agg['avg_top1_rate']*100:.0f}% | "
                    f"**متوسط Top-2:** {real_agg['avg_top2_rate']*100:.0f}%"
                )
                st.dataframe(pd.DataFrame(real_agg["calls"]), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
