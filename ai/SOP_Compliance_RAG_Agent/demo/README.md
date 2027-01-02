# RAQEEB RAG + Checklist Demo App

Interactive Streamlit demo showing **retrieval and similarity only** (no LLM, no grading verdicts).

## Run Locally (from repo root)

```powershell
cd D:\call-center-qa
$env:PYTHONIOENCODING = "utf-8"

.venv\Scripts\pip.exe install -r ai/requirements.txt
.venv\Scripts\streamlit.exe run ai/SOP_Compliance_RAG_Agent/demo/app.py
```

(`app.py` adds the repo root to `sys.path` automatically, so no `PYTHONPATH` is needed.)

## What Each Tab Proves
1. **🔍 بحث في قاعدة المعرفة:** Semantic search (`KBIndex`) + top-1 category routing across all 101 verified chunks.
2. **📋 قائمة التحقق لكل فئة:** Deterministic SOP checklist (`build_checklist` + `render_checklist_for_prompt`) with phone-mode rules, conditions, sub-items, approved alternatives, overrides, and pitfall exceptions.
3. **🎧 تجربة مكالمة:** Calls `prepare_agent_input()` on a diarized call JSON; shows warnings, 2-column transcript, role detection, category guess vs ticket, expandable cards for every checklist item (steps, forbidden, and facts) + cross-category facts group, a **Download AgentInput JSON** button, and separate evaluation against `*.expected.json`.
4. **📊 نتائج تقييم الاسترجاع:** Displays saved A/B/C ablation results from `ai/SOP_Compliance_RAG_Agent/semantic_search/eval/results.json`, horizontal `Route@1` chart with full category names, 10 worst failures, and real sample-call scores (`in pool` + `avg pool` + `at top-1`).

## Recording a Walkthrough
1. Start the app (`streamlit run ai/SOP_Compliance_RAG_Agent/demo/app.py`).
2. In Tab 1, click an example query button (e.g. `كارتي اتسرق`) to show search + top-1 routing.
3. In Tab 2, switch between `LOAN_INSTALLMENT` (`G-PHONE` not applicable) and `CARD_LOST_STOLEN` (`G-VERIFY` override).
4. In Tab 3, select `call-1.json`, expand `G-VERIFY` (sub-item matches) and `LD-F04` (cross-category fact), and click **Download AgentInput JSON**.
5. In Tab 4, show the A/B/C ablation table and real-call score.

## Deployment Notes
- **Local:** Put `DEEPINFRA_API_KEY=...` (and optional `DEMO_PASSWORD=...`) in `.env` at the repo root.
- **Deployed (e.g. Streamlit Community Cloud):** Set `DEEPINFRA_API_KEY` and optional `DEMO_PASSWORD` in platform **Secrets**; Python 3.11+, `ai/requirements.txt`, and committed `ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl` + `ai/SOP_Compliance_RAG_Agent/semantic_search/eval/results.json` are required. The index builds on first start or via **إعادة بناء الفهرس** in the sidebar.
