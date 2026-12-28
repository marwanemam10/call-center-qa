# RAQEEB RAG + Checklist Demo App

Interactive Streamlit demo showing **retrieval and similarity only** (no LLM, no grading verdicts).

## Run Locally (from repo root)

```powershell
cd D:\call-center-qa
$env:PYTHONIOENCODING = "utf-8"

# 1. Install dependencies (if streamlit is not installed yet)
.venv\Scripts\pip.exe install -r ai/requirements.txt

# 2. Ensure DEEPINFRA_API_KEY is set in .env or environment, then launch (no PYTHONPATH needed):
.venv\Scripts\streamlit.exe run ai/demo/app.py
```

## Secrets & Configuration
- **Local:** `.env` at repo root (`DEEPINFRA_API_KEY=...`, optional `DEMO_PASSWORD=...`).
- **Deployed (e.g. Streamlit Community Cloud):** set `DEEPINFRA_API_KEY` (and optional `DEMO_PASSWORD`) in the platform's **Secrets** manager. Never commit `.env` or API keys.
- All RAG settings (`embed_model`, `window_size=12`, `window_stride=6`, `evidence_top_n=2`, `facts_top_n=5`) are shared via [config.py](file:///d:/call-center-qa/ai/rag/config.py).
- Deployment requirements: Python 3.11+, `ai/requirements.txt`, committed `ai/rag/data/kb_chunks.jsonl` and `ai/rag/eval/results.json`; the embedding index (`ai/rag/data/index/`) builds on first start or via the sidebar **Rebuild Index** button.

## What Each Tab Proves
1. **بحث في قاعدة المعرفة:** Semantic search (`KBIndex`) + top-1 category routing across all 101 verified chunks.
2. **الـ Checklist لكل فئة:** Deterministic SOP checklist (`build_checklist` + `render_checklist_for_prompt`) with phone-mode rules, conditions, sub-items, approved alternatives, overrides, and pitfall exceptions.
3. **تجربة مكالمة:** Runs `prepare_agent_input()` on a diarized call JSON, displays role detection, category guess vs ticket, evidence candidates (with sub-item matches), whole-KB fact matches (including `cross_category`), a **Download AgentInput JSON** button, and separate evaluation against `*.expected.json`.
4. **نتائج تقييم الـ RAG:** Displays saved A/B/C ablation results from `ai/rag/eval/results.json`, per-category targets (`R@3 >= 0.90`, `Route@1 >= 0.80`), 10 worst failures, and real sample-call aggregate scores.

## Known Limits
- **No LLM grading:** Cosine similarity highlights candidate employee turns, not whether a step was `done` or `missed`.
- **Synthetic eval set:** `n=42` on `test` (1 query ≈ 2.4 percentage points).
