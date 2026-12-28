# RAQEEB RAG Layer — Report

## 1. What Was Built

- **KB Chunker** ([chunker.py](file:///d:/call-center-qa/ai/rag/chunker.py), [build_chunks.py](file:///d:/call-center-qa/ai/rag/build_chunks.py)):
  - Deterministic conversion of [raqeeb_kb.yaml](file:///d:/call-center-qa/ai/kb/raqeeb_kb.yaml) into [kb_chunks.jsonl](file:///d:/call-center-qa/ai/rag/data/kb_chunks.jsonl) (`101` verified chunks: `4` `global_step`, `3` `global_pitfall`, `23` `required_step`, `69` `fact`, `1` `pitfall`, `1` `override`) and [kb_excluded.jsonl](file:///d:/call-center-qa/ai/rag/data/kb_excluded.jsonl) (`1` excluded item: `ATM_DEPOSIT_NOT_REFLECTED::DN-F04`, `status=general`).
  - One chunk per atomic KB item; `text` preserves Arabic verbatim (longest `328` chars, shortest `46` chars); `embed_text` appends resolved `source_questions` and category `aliases`; `metadata.item_json` preserves all original fields.
- **Deterministic SOP Bundle** ([bundle.py](file:///d:/call-center-qa/ai/rag/bundle.py)):
  - `list_kb_keys()` returns all `14` `kb_key`s in YAML order.
  - `get_sop_bundle(kb_key)` returns a Pydantic v2 `SOPBundle` (raising `UnknownCategoryError` for unknown keys), sorting `category_steps` by `order` and keeping items as plain dicts.
  - `render_for_prompt(bundle)` renders a deterministic Arabic prompt block including all item IDs, overrides with both the overridden step ID and step text, and all grading/routing metadata (`mandatory`, `applies_when`, `order`, `order_matters`, `any_order`, `must_precede`, `position`, `evidence_source`, `detect`, `sub_items`, `approved_alternatives`, `values`). Max rendered prompt size: `LOAN_REQUIREMENTS` (`4129` chars).
- **Semantic Index & Filtered Search** ([index.py](file:///d:/call-center-qa/ai/rag/index.py)):
  - `SentenceTransformerEmbedder` (configurable via `RAQEEB_EMBED_MODEL`, default `BAAI/bge-m3`, and `RAQEEB_DEVICE`, default `cpu`) with per-model query/passage prefix support (including `intfloat/multilingual-e5-*`).
  - `build_index()` embeds `embed_text`, L2-normalizes, and saves `embeddings.npy`, `ids.json`, and `meta.json` (with `chunks_sha256`).
  - `KBIndex.load()` raises `StaleIndexError` if the chunks file SHA-256 no longer matches `meta.json`.
  - `KBIndex.search()` filters by `kb_key` (`include_global` optional) and `section_types` **before** cosine-similarity ranking.
- **Evaluation Harness** ([queries_ar.jsonl](file:///d:/call-center-qa/ai/rag/eval/queries_ar.jsonl), [check_leakage.py](file:///d:/call-center-qa/ai/rag/eval/check_leakage.py), [eval_retrieval.py](file:///d:/call-center-qa/ai/rag/eval/eval_retrieval.py)):
  - `84` Egyptian-dialect Arabic queries (`6` per category, `3` `dev` / `3` `test` stratified across all `14` categories, `customer` and `employee` styles).
  - `check_leakage.py` verifies `0` 4-gram word overlaps with any KB item text.
  - `eval_retrieval.py` evaluates in-category `recall@1/3/5` & `MRR`, unfiltered category routing `top-1` & `top-5 majority` accuracy, and ablation across variants **(A)** raw item text, **(B)** `text` with prefix, and **(C)** `embed_text`.
  - **Note on eval set:** `queries_ar.jsonl` is synthetic and optimistic; it should be replaced by real call-derived queries once available.

## 2. How to Run

```powershell
$env:PYTHONIOENCODING = "utf-8"

# 1. Validate KB
.venv\Scripts\python.exe ai/kb/validate_kb.py ai/kb/raqeeb_kb.yaml

# 2. Rebuild deterministic chunks
.venv\Scripts\python.exe -m ai.rag.build_chunks

# 3. Run unit tests (slow real-model test skipped by default)
.venv\Scripts\python.exe -m pytest ai/rag/tests -q

# 4. Check anti-leakage on eval queries
.venv\Scripts\python.exe -m ai.rag.eval.check_leakage

# 5. Build real index + run ablation evaluation (once sentence-transformers & BAAI/bge-m3 finish downloading)
.venv\Scripts\python.exe -m ai.rag.eval.eval_retrieval
```

## 3. Evaluation Numbers

- **Real-model (`BAAI/bge-m3`) evaluation:** Not yet executed because `pip install sentence-transformers` (`torch` 132.1 MB) is still downloading on the current slow connection (~36 KB/s). Run `.venv\Scripts\python.exe -m ai.rag.eval.eval_retrieval` once the install and model download complete to populate `ai/rag/eval/results.json` with Variant A/B/C `dev` vs `test` metrics and the 10 worst failures.
- **Ticket-description sanity check:** Skipped because `ai/kb/sample_tickets.csv` is not present in `ai/kb/`.

## 4. KB Issues Found

Logged in [KB_ISSUES.md](file:///d:/call-center-qa/ai/kb/KB_ISSUES.md) (without modifying [raqeeb_kb.yaml](file:///d:/call-center-qa/ai/kb/raqeeb_kb.yaml)):
1. `LOAN_REQUIREMENTS` (`LR-F11`) references `تطبيق ALEXBANK Mobile Banking`, while `bank_ar` and all Arabic bank references in `raqeeb_kb.yaml` (`CA-02`, `CA-F03`, `AW-02`, `PA-03`, `CN-F01`) use `بنك رقيب`.
2. `ATM_DEPOSIT_NOT_REFLECTED` (`DN-F04`) has `status: general` and is intentionally excluded from `kb_chunks.jsonl`.

## 5. Assumptions

- `get_sop_bundle()` loads directly from `raqeeb_kb.yaml` because category-level fields (`registered_phone_required`, `verification_profile`) and `excluded_ids` are not stored on individual chunks.
- `override` chunks format `text` as `{global_step}: {behavior}` with `item_id = OVERRIDE::{global_step}` and `status = null`.
- Added `!ai/rag/data/` in `.gitignore` above `ai/rag/data/index/` so `kb_chunks.jsonl` and `kb_excluded.jsonl` can be committed while `data/` remains ignored elsewhere.

## 6. What Was Not Done

- Real-model (`BAAI/bge-m3`) embedding index build, `@pytest.mark.slow` test, and `eval_retrieval.py` run (left `pip install sentence-transformers` running in the background as requested).
- `sample_tickets.csv` sanity check (file not present).
