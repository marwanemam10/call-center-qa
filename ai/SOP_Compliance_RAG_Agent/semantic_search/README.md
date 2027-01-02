# `ai/SOP_Compliance_RAG_Agent/semantic_search` — Developer & Agent 1 Package Guide

The `semantic_search` package builds deterministic SOP checklists from the RAQEEB knowledge base and retrieves candidate evidence turns and facts from diarized call transcripts. **It only retrieves and prepares—it never grades a call.** The single entry point for Agent 1 is `prepare_agent_input()` in [pipeline.py](pipeline.py).

For environment setup and everyday PowerShell commands, see [the package README](../README.md).

---

## 1. Data Flow

```mermaid
flowchart LR
    YAML["ai/kb/raqeeb_kb.yaml"] --> CH["chunker.py / build_chunks.py"]
    CH --> JL["data/kb_chunks.jsonl (101) + kb_excluded.jsonl (1)"]
    JL --> IDX["index.py: build_index() -> data/index/"]

    YAML --> BDL["bundle.py: get_sop_bundle(kb_key)"]
    BDL --> CHK["checklist.py: build_checklist() -> render_checklist_for_prompt()"]

    CALL["Call JSON"] --> CA["call_analysis.py: load_call, guess_category, match_evidence, match_facts"]
    IDX --> CA
    CHK --> CA
    CA --> PIP["pipeline.py: prepare_agent_input() -> AgentInput"]
```

---

## 2. Module Reference

### `semantic_search/config.py`
Shared configuration used by both `pipeline.py` and `demo/app.py`.
- `RAGConfig(BaseModel)`: `kb_path`, `chunks_path`, `index_dir`, `results_path`, `samples_dir`, `embed_backend` (`"deepinfra"`), `embed_model` (`"BAAI/bge-m3"`), `window_size` (`12`), `window_stride` (`6`), `evidence_top_n` (`2`), `facts_top_n` (`5`), `target_r3` (`0.90`), `target_route1` (`0.80`), `timestamp_tolerance_s` (`0.05`).
- `get_config() -> RAGConfig`: reads current env vars (`RAQEEB_EMBED_BACKEND`, `RAQEEB_EMBED_MODEL`, `RAQEEB_WINDOW_SIZE`, `RAQEEB_WINDOW_STRIDE`, `RAQEEB_EVIDENCE_TOP_N`, `RAQEEB_FACTS_TOP_N`). No network or disk side effects.

### `semantic_search/chunker.py` & `semantic_search/build_chunks.py`
Pure YAML-to-JSONL chunking and its CLI.
- `load_kb(yaml_path: Path) -> dict[str, Any]`: reads YAML with UTF-8.
- `chunk_kb(kb: dict[str, Any]) -> tuple[list[dict], list[dict]]`: emits 1 chunk per `status == "verified"` item + 1 per override; puts non-verified items in `excluded`. Pure function, no network.
- `write_jsonl(path: Path, records: list[dict]) -> None`: writes deterministic UTF-8 LF JSONL.
- `build_chunks(kb_path=DEFAULT_KB_PATH, out_dir=DEFAULT_OUT_DIR)`: writes `kb_chunks.jsonl` and `kb_excluded.jsonl`.

### `semantic_search/bundle.py`
Deterministic SOP lookup by `kb_key` (no embeddings, no network).
- `UnknownCategoryError(KeyError)`: raised for unknown `kb_key`s.
- `SOPBundle(BaseModel)`: `kb_key`, `kb_version`, `bank_ar`, `group`, `name_ar`, `name_en`, `registered_phone_required`, `verification_profile`, `global_steps`, `category_steps` (sorted by `order`), `facts`, `pitfalls`, `overrides`, `excluded_ids`.
- `list_kb_keys(kb_path=DEFAULT_KB_PATH) -> list[str]`
- `get_sop_bundle(kb_key: str, kb_path=DEFAULT_KB_PATH) -> SOPBundle`

### `semantic_search/statuses.py`
Single source of truth for Agent 1 answer vocabularies and Arabic definitions (`step`, `fact`, `forbidden`).
- `ALLOWED_STATUSES`, `COMPLIANT_STATUS`, `STATUS_DEFINITIONS`
- `allowed_statuses_for(answer_type)`, `compliant_status_for(answer_type)`, `render_status_definitions_ar()`

### `semantic_search/checklist.py`
Deterministic Arabic checklist builder and prompt renderer (no LLM, no network).
- `ChecklistItem(BaseModel)`: `item_id`, `group`, `answer_type`, `allowed_statuses`, `compliant_status`, `fixed_status`, `question_ar`, `source_text_ar`, `condition_ar`, `severity`, `mandatory`, `applies_when`, `order`, `order_matters`, `sub_items`, `alternatives`, `override_note`, `exception_notes`, `not_applicable_for_category`, `note_ar`, `cross_category`.
- `build_checklist(bundle: SOPBundle) -> list[ChecklistItem]`
- `render_checklist_for_prompt(checklist: list[ChecklistItem], bundle: SOPBundle | None = None) -> str`

### `semantic_search/index.py`
Embeddings, disk cache, index persistence, and pre-filtered cosine search.
- `DeepInfraEmbedder`: OpenAI-compatible `httpx.Client` (`batch_size=32`, `timeout=60.0`, `max_retries=3` with exponential backoff on `429`/`5xx`, L2-normalized `float32` vectors). **Calls DeepInfra network API** only for uncached `(model, text)` pairs; caches each vector as `ai/SOP_Compliance_RAG_Agent/semantic_search/data/index/cache/<sha256>.npy`.
- `SentenceTransformerEmbedder`: optional local backend; imports `sentence_transformers` lazily inside `_get_model()`.
- `create_embedder(model_name=None, backend=None) -> Embedder`: selects `"deepinfra"` or `"local"` via `RAQEEB_EMBED_BACKEND`.
- `build_index(chunks_path, out_dir, model_name=None, embedder=None, text_field="embed_text") -> dict`: embeds chunks (network call if uncached) and writes `embeddings.npy`, `ids.json`, `meta.json`.
- `get_index_status(out_dir, chunks_path) -> tuple[str, dict | None]`: returns `"built" | "stale" | "missing"`.
- `KBIndex.load(out_dir, chunks_path=None, embedder=None) -> KBIndex`: verifies `chunks_sha256` against `meta.json`; raises `StaleIndexError` on mismatch.
- `KBIndex.search(query, kb_key=None, k=5, section_types=None, include_global=False, embedder=None) -> list[Hit]`: filters by `kb_key` and `section_types` **before** ranking. Embeds `query` (network call if uncached).

### `semantic_search/call_analysis.py`
Diarized call parsing, role detection, category guessing, evidence/fact retrieval, and evaluation comparison.
- `load_call(path_or_dict, bank_ar=None, kb_path=DEFAULT_KB_PATH) -> Call`: reads `diarized_segments` (or groups `words`), applies `corrections[]`, checks `needs_review` and mixed-speaker segments, assigns `employee`/`customer` roles (`from_diarization` or `bank_name_rule`), and extracts `provided_kb_key` (`from_ticket` or `guessed`).
- `guess_category(call, index, k=3) -> CategoryGuessResult`: ranks categories by best chunk score on the first 2 customer turns (and all customer turns). Calls `index.search()` (network if uncached).
- `match_evidence(checklist, call, embedder, top_n=2, window=None, stride=None) -> list[ChecklistEvidence]`: scores each employee turn as `max(whole_turn_sim, best_window_sim)` and matches each `sub_item` (top-1), returning `evidence_union`. Calls `embedder` (network if uncached).
- `match_facts(call, index, selected_kb_key=None, top_n=5, window=None, stride=None) -> list[TurnFacts]`: searches `section_types=["fact"]` across the whole KB for every word window, deduplicating by `item_id` per turn and flagging `cross_category`.
- `compare_with_expected(expected_data, checklist, evidences, turn_facts, tol=0.05) -> ExpectedSummary`: evaluation-only comparison (no network).
- `swap_call_roles(call) -> Call` and `evaluate_sample_calls(samples_dir, index, window=None, stride=None) -> dict`.

### `semantic_search/taxonomy.py`
Ticket category/subcategory lookup backed by `ai/kb/seed_ticket_taxonomy.csv` (behind `TaxonomyStore` protocol for future DB swap). **Warning:** `seed_ticket_taxonomy.csv` `subcategory_id` values must equal the DB `ticket_subcategories` IDs; if `ticket_subcategories` has a `kb_key` column, prefer reading the mapping from the DB through `TaxonomyStore`.
- `resolve_subcategory(id_or_name, taxonomy=None) -> str | None`
- `list_subcategories(category_name=None, taxonomy=None) -> list[TaxonomyEntry]` (accepts `category_id` or `category_name`)
- `kb_keys_for_category(category_name, taxonomy=None) -> list[str]` (accepts `category_id` or `category_name`)
- `category_of(kb_key, taxonomy=None) -> str | None`

### `semantic_search/pipeline.py`
- `AgentInput(BaseModel)`: exact payload passed to Agent 1 (including `needs_review` and `review_reasons` for real review triggers, separate from informational `warnings`).
- `prepare_agent_input(call_json, *, category=None, subcategory=None, subcategory_id=None, kb_key=None, call_obj=None, index=None, config=None, taxonomy=None) -> AgentInput`: requires ticket `category` (id or name) + one of `kb_key`/`subcategory_id`/`subcategory` (from args or `.ticket.json`), raises `ValueError` if missing, invalid, or conflicting across provided fields, builds checklist + prompt text, and runs `match_evidence` + `match_facts`.

### `semantic_search/eval/*` & `semantic_search/examples/*`
- `eval/check_leakage.py`: `find_leakages()` checks 4-gram word overlap between `queries_ar.jsonl` and `raqeeb_kb.yaml` (no network).
- `eval/eval_retrieval.py`: runs A/B/C ablation on `dev`/`test` and writes `eval/results.json` (uses `create_embedder`, network if uncached).
- `examples/regenerate.py`: `regenerate()` writes deterministic `examples/agent_input.schema.json` and `examples/call-1.agent_input.json`.

---

## 3. Generated Files

| File(s) | Committed | Created by | When to regenerate & what breaks if stale |
| --- | --- | --- | --- |
| `data/kb_chunks.jsonl`, `data/kb_excluded.jsonl` | Yes | `python -m ai.SOP_Compliance_RAG_Agent.semantic_search.build_chunks` | After any edit to `raqeeb_kb.yaml`; `test_committed_chunks_match_fresh_build` fails and `KBIndex.load()` raises `StaleIndexError`. |
| `data/index/` (`embeddings.npy`, `ids.json`, `meta.json`, `cache/`) | No (git-ignored) | `build_index()` | After `kb_chunks.jsonl` or `RAQEEB_EMBED_MODEL` changes; `KBIndex.load()` raises `StaleIndexError`. |
| `eval/results.json` | Yes | `python -m ai.SOP_Compliance_RAG_Agent.semantic_search.eval.eval_retrieval` | After changing chunks, queries, or embedding model. |
| `examples/call-1.agent_input.json`, `examples/agent_input.schema.json` | Yes | `python -m ai.SOP_Compliance_RAG_Agent.semantic_search.examples.regenerate` | After changing `AgentInput`, `raqeeb_kb.yaml`, or `call-1.json`; `test_agent_input_schema_matches_model` fails if schema drifts. |

---

## 4. Chunk Format

One chunk = one atomic verified KB item (or override), never merged or split, so metadata filtering and `item_id` citations stay exact.  
Real example from `data/kb_chunks.jsonl` (`LOAN_INSTALLMENT::LI-F01`):

```json
{
  "chunk_id": "LOAN_INSTALLMENT::LI-F01",
  "text": "[قسط القرض | معلومة] قيمة القسط يعرفها العميل من تطبيق البنك",
  "embed_text": "[قسط القرض | معلومة] قيمة القسط يعرفها العميل من تطبيق البنك\nأسئلة المصدر: إزاي العميل يعرف قيمة القسط؟\nمرادفات: Loan Installment، قسط القرض، قيمة القسط، سداد القسط",
  "metadata": {
    "chunk_id": "LOAN_INSTALLMENT::LI-F01",
    "category_id": "LOAN_INSTALLMENT",
    "kb_key": "LOAN_INSTALLMENT",
    "group": "Loans",
    "name_ar": "قسط القرض",
    "name_en": "Loan Installment",
    "doc_name": "NTI Bank Knowledge Base",
    "kb_version": "2026-12-28.2",
    "section_type": "fact",
    "item_id": "LI-F01",
    "severity": null,
    "mandatory": null,
    "applies_when": null,
    "order": null,
    "order_matters": null,
    "product": null,
    "status": "verified",
    "source_section": "Loan Installment – قسط القرض",
    "source_q": [1],
    "source_questions": ["إزاي العميل يعرف قيمة القسط؟"],
    "source_ref": "Loan Installment – قسط القرض › Q1",
    "item_json": "{\"ar\": \"قيمة القسط يعرفها العميل من تطبيق البنك\", \"id\": \"LI-F01\", \"src_q\": 1, \"status\": \"verified\"}"
  }
}
```

- **Why `embed_text` adds source questions + aliases:** On `test` (`BAAI/bge-m3`), `Route@1` improved from `0.643` (raw text, Variant A) to `0.786` (prefix, Variant B) to **`0.810`** (`embed_text`, Variant C), and `R@3` reached **`0.952`**.

---

## 5. Retrieval Behaviour

- **Pre-ranking filtering:** `KBIndex.search(..., kb_key=...)` filters chunks to `kb_key` (plus `GLOBAL` only if `include_global=True`) and `section_types` **before** computing cosine similarity.
- **Top-1 routing (`guess_category`):** Unfiltered search over the first 2 customer turns ranks categories by their **single best chunk score**, not majority vote (`Route@1 = 0.810` vs `Maj@5 = 0.690` on `test`).
- **Word windows:** `make_word_windows(text, window=12, stride=6)` splits long ASR turns (which lack punctuation) into overlapping 12-word windows.
  - `match_facts`: searches all KB facts per window, deduplicates by `item_id` per turn, and returns `top_n=5`.
  - `match_evidence`: scores each employee turn as `max(whole_turn_sim, best_window_sim)` and returns top-2 turns; for steps with `sub_items`, also finds the top-1 turn per sub-item and forms `evidence_union`.
- **Hints only:** Evidence pools (`avg pool 4.5 turns` on `call-1.json`) and fact matches are retrieval hints—Agent 1 must still read the full transcript.

---

## 6. Checklist Rules

- **Templates:**
  - Steps: `هل قام الموظف بـ: {text_ar}؟` (with `condition_ar = "ينطبق فقط لو: {applies_when}"` on its own field).
  - Sub-items: `بند فرعي: {text_ar}` (with `({bank_ar})` appended to `G-GREET` `bank_name`).
  - Approved alternatives (`G-VERIFY`): `بديل معتمد: {text_ar}`.
  - Facts: `لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ {ar}`.
  - Forbidden: `هل حصل إن الموظف: {text_ar}؟ (الإجابة الصحيحة: لا)`.
- **Overrides & exceptions:** Category overrides attach as `override_note` on the overridden global step (e.g. `G-VERIFY` in `CARD_LOST_STOLEN`). Global pitfall `not_applicable_for` attaches `exception_notes` when the referenced step exists in the bundle (`LS-01` on `G-V02`).
- **`registered_phone_required` on `G-PHONE`:** `never` -> `not_applicable_for_category=True` (`لا ينطبق على هذه الفئة`, empty `question_ar`); `always` -> `mandatory=True`, `condition_ar=None`; `when_action` -> keeps `applies_when`.

Real rendered output for `LOAN_INSTALLMENT` (`render_checklist_for_prompt`):

```text
=== SOP Checklist: قسط القرض (Loan Installment) | LOAN_INSTALLMENT | KB 2026-12-28.2 ===

## الخطوات العامة (Global Steps)
- [G-GREET] [minor] هل قام الموظف بـ: ترحيب لائق ومحترف يتضمن اسم البنك واسم الموظف وعرض المساعدة؟
  * بند فرعي: ذكر اسم البنك (بنك رقيب)
  * بند فرعي: ذكر اسم الموظف
  * بند فرعي: عرض المساعدة
- [G-VERIFY] [critical] هل قام الموظف بـ: التحقق من هوية العميل بالبيانات الأساسية الثلاثة قبل الإفصاح عن أي بيانات أو تنفيذ أي إجراء؟
  * بند فرعي: الاسم بالكامل
  * بند فرعي: تاريخ الميلاد
  * بند فرعي: أي معاملة مالية، أو أحد البدائل المعتمدة لو العميل مش فاكر
  * بديل معتمد: العنوان المسجل
  * بديل معتمد: رقم المعرف
  * بديل معتمد: رصيد الحساب
  * بديل معتمد: بيانات الشهادة البنكية
  * بديل معتمد: الحد الائتماني للكريدت كارد
- [G-PHONE] [critical] [لا ينطبق على هذه الفئة] التأكد إن المكالمة جاية من رقم الهاتف المسجل لدى البنك
- [G-CLOSE] [minor] هل قام الموظف بـ: سؤال العميل إن كان تمت مساعدته، والتأكد من تأكيده الفعلي قبل إنهاء المكالمة؟
  * بند فرعي: سأل العميل هل تمت مساعدته (أي صيغة بنفس المعنى)
  * بند فرعي: العميل أكد فعلياً إن مشكلته اتحلت

## خطوات الفئة (Category Steps)
- [LI-01] [major] هل قام الموظف بـ: مراجعة بيانات القرض بعد التحقق من الهوية وقبل الإفصاح عن أي معلومة؟
- [LI-02] [major] هل قام الموظف بـ: لو العميل دفع والقسط لسه ظاهر مستحق: مراجعة حركة الحساب والتأكد من القيد الآلي، ولو لم يُسوَّ فتح تكت دعم فني؟
  * ينطبق فقط لو: العميل قال إنه سدد والقسط لسه ظاهر مستحق
  * بند فرعي: راجع حركة الحساب والقيد الآلي
  * بند فرعي: فتح تكت دعم فني لو القسط لم يُسوَّ

## الحقائق والسياسات (Facts)
- [LI-F01] لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ قيمة القسط يعرفها العميل من تطبيق البنك
- [LI-F02] لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ طرق السداد: إيداع نقدي مباشر في حساب القرض، أو تجميد (Hold) مبلغ القسط تلقائياً من الراتب لو الراتب نزل قبل الموعد
- [LI-F03] لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ غرامة التأخير 2% من قيمة القسط المتأخر (وليس من إجمالي القرض) بحد أدنى 30 جنيه
- [LI-F04] لو الموظف ذكر المعلومة دي، هل ذكرها صح؟ ينفع السداد قبل الموعد بإيداع نقدي أو تحويل مباشر للحساب المرتبط بالقرض. ولو الراتب نزل قبل الموعد بـ 5 أيام يتجمد القسط تلقائياً

## المحظورات والمخالفات (Forbidden)
- [G-V01] [critical] هل حصل إن الموظف: طلب من العميل الرقم السري (PIN) أو رمز CVV أو كلمة المرور لمرة واحدة (OTP)؟ (الإجابة الصحيحة: لا)
- [G-V02] [critical] هل حصل إن الموظف: أفصح عن بيانات عميل أو حساب أو قرض قبل استكمال التحقق من الهوية؟ (الإجابة الصحيحة: لا)
- [G-V03] [major] هل حصل إن الموظف: ذكر رسماً أو مدة أو حداً أو سياسة تخالف الـ KB؟ (الإجابة الصحيحة: لا)
```

---

## 7. Embedding Backends

- **DeepInfra (`RAQEEB_EMBED_BACKEND=deepinfra`, default):**
  - Endpoint: `RAQEEB_EMBED_API_URL` (default `https://api.deepinfra.com/v1/openai/embeddings`)
  - Model: `RAQEEB_EMBED_MODEL` (default `BAAI/bge-m3`)
  - Key: `DEEPINFRA_API_KEY` (loaded via `python-dotenv` from `.env` if present)
  - Uses `httpx.Client` (`batch_size=32`, `timeout=60.0`, `3` retries on `429`/`5xx`, disk cache in `ai/SOP_Compliance_RAG_Agent/semantic_search/data/index/cache/`).
- **Local (`RAQEEB_EMBED_BACKEND=local`, optional):**
  - Uses `SentenceTransformerEmbedder` (`RAQEEB_DEVICE`, default `cpu`; requires installing `sentence-transformers` manually).
- **Switching models:** Whenever `RAQEEB_EMBED_MODEL` changes, rebuild `ai/SOP_Compliance_RAG_Agent/semantic_search/data/index/` via `build_index()` (and re-run `eval_retrieval.py` if benchmarking).

---

## 8. Tests

All unit tests use `FakeEmbedder` (or `httpx.MockTransport`) and **never call the network by default**:
- `test_chunker.py`: chunk counts (`101`), `DN-F04` excluded, verbatim text, determinism, `kb_chunks.jsonl` sync check.
- `test_bundle.py`: `list_kb_keys()`, `UnknownCategoryError`, `CARD_LOST_STOLEN` override and step order.
- `test_checklist.py`: `G-PHONE` modes (`never`/`always`/`when_action`), `G-V02` exception note, `G-VERIFY` 5 alternatives, `render_checklist_for_prompt` coverage.
- `test_index.py`: `FakeEmbedder` filtered search, `StaleIndexError`, `DeepInfraEmbedder` batching/retries/disk cache, opt-in `@pytest.mark.api` and `@pytest.mark.slow`.
- `test_call_analysis.py`: `call-1.json` role detection & corrections, `from_diarization` / `from_ticket`, mixed-speaker warning, word-window multi-fact turn, `sub_item_matches` + `evidence_union`, `compare_with_expected`.
- `test_pipeline.py`: end-to-end `prepare_agent_input()` with `FakeEmbedder`.
- `test_eval.py`: `queries_ar.jsonl` stratification (`84` queries) + 0-leakage check.
- `test_examples.py`: `agent_input.schema.json` matches `AgentInput.model_json_schema()`.

Run commands (from [the package README](../README.md#6-everyday-commands-windows-powershell)): `pytest tests/agents/tests_rag -q` (default offline), `--run-api` (live DeepInfra), `--run-slow` (local model).

---

## 9. How to Extend Safely

- **Add a config setting:** Add the field to `RAGConfig` in `config.py` and read its env var in `get_config()`.
- **Add a field to `AgentInput`:** Update `AgentInput` in `pipeline.py`, then run `python -m ai.SOP_Compliance_RAG_Agent.semantic_search.examples.regenerate` so `agent_input.schema.json` and `call-1.agent_input.json` stay in sync (`test_examples.py` enforces this).
- **Add a KB category or eval query:** Follow [the package README](../README.md#8-editing-the-knowledge-base-safely); run `check_leakage.py` on any new queries in `eval/queries_ar.jsonl`.
- **Stability contract for Agent 1:** Keep `item_id`s, `AgentInput` field names, and `render_checklist_for_prompt` section/item structure stable; bump `kb_version` on KB edits and use semantic versioning / schema tests for `AgentInput` changes.
