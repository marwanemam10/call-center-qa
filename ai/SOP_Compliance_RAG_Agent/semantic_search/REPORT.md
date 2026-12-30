# RAQEEB RAG Layer — Report

## 1. What Was Built

- **KB Chunker** ([chunker.py](file:///d:/call-center-qa/ai/rag/chunker.py), [build_chunks.py](file:///d:/call-center-qa/ai/rag/build_chunks.py)):
  - Deterministic conversion of [raqeeb_kb.yaml](file:///d:/call-center-qa/ai/kb/raqeeb_kb.yaml) (`kb_version: 2026-12-28.2`) into [kb_chunks.jsonl](file:///d:/call-center-qa/ai/rag/data/kb_chunks.jsonl) (`101` verified chunks: `4` `global_step`, `3` `global_pitfall`, `23` `required_step`, `69` `fact`, `1` `pitfall`, `1` `override`) and [kb_excluded.jsonl](file:///d:/call-center-qa/ai/rag/data/kb_excluded.jsonl) (`1` excluded item: `ATM_DEPOSIT_NOT_REFLECTED::DN-F04`, `status=general`).
  - One chunk per atomic KB item; `text` preserves Arabic verbatim (longest `328` chars, shortest `46` chars); `embed_text` appends resolved `source_questions` and category `aliases`; `metadata.item_json` preserves all original fields.
- **Deterministic SOP Bundle** ([bundle.py](file:///d:/call-center-qa/ai/rag/bundle.py)):
  - `list_kb_keys()` returns all `14` `kb_key`s in YAML order.
  - `get_sop_bundle(kb_key)` returns a Pydantic v2 `SOPBundle` (raising `UnknownCategoryError` for unknown keys), sorting `category_steps` by `order` and keeping items as plain dicts.
  - `render_for_prompt(bundle)` renders a deterministic Arabic prompt block including all item IDs, overrides with both the overridden step ID and step text, and all grading/routing metadata (`mandatory`, `applies_when`, `order`, `order_matters`, `any_order`, `must_precede`, `position`, `evidence_source`, `detect`, `sub_items`, `approved_alternatives`, `values`). Max rendered prompt size: `LOAN_REQUIREMENTS` (`4129` chars).
- **Semantic Index & Filtered Search** ([index.py](file:///d:/call-center-qa/ai/rag/index.py)):
  - `DeepInfraEmbedder` (default backend `RAQEEB_EMBED_BACKEND=deepinfra`, endpoint `https://api.deepinfra.com/v1/openai/embeddings`, model `RAQEEB_EMBED_MODEL=BAAI/bge-m3`, key from `DEEPINFRA_API_KEY` via `.env`/env, `httpx` with batches of `32`, `60s` timeout, `3` retries on `429`/`5xx`, L2-normalization, and SHA-256 disk cache under `ai/rag/data/index/cache/`). Optional `SentenceTransformerEmbedder` (`RAQEEB_EMBED_BACKEND=local`) imports `sentence_transformers` lazily.
  - `build_index()` embeds `embed_text`, L2-normalizes, and saves `embeddings.npy`, `ids.json`, and `meta.json` (`backend`, `model`, `dim=1024`, `kb_version`, `chunk_count=101`, `chunks_sha256`).
  - `KBIndex.load()` raises `StaleIndexError` if `kb_chunks.jsonl` SHA-256 no longer matches `meta.json`.
  - `KBIndex.search()` filters by `kb_key` (`include_global` optional) and `section_types` **before** cosine-similarity ranking.
- **Evaluation Harness** ([queries_ar.jsonl](file:///d:/call-center-qa/ai/rag/eval/queries_ar.jsonl), [check_leakage.py](file:///d:/call-center-qa/ai/rag/eval/check_leakage.py), [eval_retrieval.py](file:///d:/call-center-qa/ai/rag/eval/eval_retrieval.py)):
  - `84` Egyptian-dialect Arabic queries (`6` per category, `3` `dev` / `3` `test` stratified across all `14` categories, `customer` and `employee` styles).
  - `check_leakage.py` verifies `0` 4-gram word overlaps with any KB item text.
  - **Note on eval set:** `queries_ar.jsonl` is synthetic and optimistic; it should be replaced by real call-derived queries once available.

## 2. How to Run

```powershell
$env:PYTHONIOENCODING = "utf-8"

# 1. Validate KB
.venv\Scripts\python.exe ai/kb/validate_kb.py ai/kb/raqeeb_kb.yaml

# 2. Rebuild deterministic chunks
.venv\Scripts\python.exe -m ai.rag.build_chunks

# 3. Run unit tests (live API & local-model tests skipped by default)
.venv\Scripts\python.exe -m pytest ai/rag/tests -q

# 4. Check anti-leakage on eval queries
.venv\Scripts\python.exe -m ai.rag.eval.check_leakage

# 5. Build DeepInfra index + run A/B/C ablation evaluation (requires DEEPINFRA_API_KEY)
.venv\Scripts\python.exe -m ai.rag.eval.eval_retrieval
```

## 3. Evaluation Results (`BAAI/bge-m3` via DeepInfra API)

### Ablation Across Chunk Variants (`dev` n=42, `test` n=42)

| Variant | Split | R@1 | R@3 | R@5 | MRR | Route@1 | Maj@5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **A** (raw item text only) | `dev` | 0.732 | 0.946 | 0.988 | 0.931 | 0.714 | 0.643 |
| **A** (raw item text only) | `test` | 0.655 | 0.935 | 0.988 | 0.862 | 0.643 | 0.643 |
| **B** (`text` with `[category \| kind \| severity]` prefix) | `dev` | 0.685 | 0.923 | 0.970 | 0.876 | 0.833 | 0.833 |
| **B** (`text` with `[category \| kind \| severity]` prefix) | `test` | 0.726 | 0.929 | 0.958 | 0.899 | 0.786 | 0.714 |
| **C** (`embed_text`: prefix + source questions + aliases) | `dev` | 0.673 | 0.958 | 1.000 | 0.889 | 0.881 | 0.738 |
| **C** (`embed_text`: prefix + source questions + aliases) | `test` | **0.774** | **0.952** | **0.958** | **0.927** | **0.810** | 0.690 |

- **Targets on `test` (Variant C):**
  - In-category `recall@3 >= 0.90`: **0.952 (PASS)**
  - Category routing `top-1 >= 0.80`: **0.810 (PASS)**
- **Ticket-description sanity check:** Skipped (`ai/kb/sample_tickets.csv` is not present in `ai/kb/`).

### Per-Category Breakdown (Variant C, `test`)

| Category (`kb_key`) | n | R@1 | R@3 | R@5 | MRR | Route@1 | Maj@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ACCOUNT_OPENING` | 3 | 0.833 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `ATM_CASH_NOT_DISPENSED` | 3 | 0.667 | 1.000 | 1.000 | 0.833 | 1.000 | 1.000 |
| `ATM_DEPOSIT_NOT_REFLECTED` | 3 | 0.667 | 1.000 | 1.000 | 1.000 | 0.333 | 0.667 |
| `ATM_WITHDRAWAL` | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 0.667 | 0.667 |
| `CARD_ACTIVATION` | 3 | 0.667 | 1.000 | 1.000 | 0.833 | 0.667 | 0.333 |
| `CARD_ISSUANCE` | 3 | 0.833 | 1.000 | 1.000 | 1.000 | 0.667 | 0.667 |
| `CARD_LOST_STOLEN` | 3 | 0.667 | 0.667 | 0.750 | 0.750 | 1.000 | 1.000 |
| `CARD_PIN_ATTEMPTS` | 3 | 0.500 | 0.667 | 0.667 | 0.722 | 1.000 | 1.000 |
| `CC_OUTSTANDING_BALANCE` | 3 | 0.833 | 1.000 | 1.000 | 1.000 | 0.667 | 0.000 |
| `CC_PAYMENT_DUE_DATE` | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.667 |
| `LOAN_CLEARANCE` | 3 | 0.833 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `LOAN_INSTALLMENT` | 3 | 0.500 | 1.000 | 1.000 | 0.833 | 0.667 | 0.667 |
| `LOAN_INSTALLMENT_DUE_DATE` | 3 | 0.833 | 1.000 | 1.000 | 1.000 | 0.667 | 0.333 |
| `LOAN_REQUIREMENTS` | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.667 |

## 4. Top 10 Worst Failures (Variant C) & Diagnosis

1. **`Q54` (`test`, `CARD_PIN_ATTEMPTS`, `R@3=0.000`, `MRR=0.167`):** `ناسي الباسورد خالص بعد ما الكارت اتقفل، أتصرف إزاي؟` — Expected `PA-03`, got `PA-F03, PA-F01, PA-F04`. Query uses colloquial `ناسي الباسورد` + `اتقفل`, whereas `PA-03` uses `نسي الـ PIN` / `Change PIN/Password` and `PA-F01`/`PA-F04` matched `الكارت` + `اتقفل`/`PIN`.
2. **`Q41` (`test`, `CARD_LOST_STOLEN`, `R@3=0.000`, `MRR=0.250`):** `العميل وقف الكارت وعايز يطلع غيره، أعمل معاه إيه قبل الإصدار والرسوم كام؟` — Expected `LS-03, LS-04, LS-05, LS-F02` (4 items, so `R@3` is capped at `0.750` anyway), got `LS-01, LS-V01, LS-02`. The phrase `وقف الكارت` pulled the card-blocking steps (`LS-01`, `LS-V01`, `LS-02`) ahead of replacement steps.
3. **`Q79` (`dev`, `ATM_DEPOSIT_NOT_REFLECTED`, `R@3=0.500`, `MRR=0.500`, `Route@1=ATM_CASH_NOT_DISPENSED`):** `عملت إيداع نقدي في الماكينة والفلوس مسمعتش في رصيدي، أتصرف إزاي؟` — Expected `DN-01, DN-02`, got `DN-F02, DN-02, DN-03`. Unfiltered routing confused ATM deposit vs ATM cash-not-dispensed.
4. **`Q25` (`dev`, `CARD_ACTIVATION`, `R@3=0.500`, `MRR=1.000`):** `الفيزا الجديدة وصلتني وعايز أشغلها دلوقتي أعمل إيه؟` — Expected `CA-01, CA-F01`, got `CA-01, CA-F02, CA-F04`. `CA-02`/`CA-F01` ranked below `CA-F02` (`التفعيل فوري`) on `دلوقتي`.
5. **`Q73` (`dev`, `ATM_CASH_NOT_DISPENSED`, `R@3=0.500`, `MRR=1.000`):** `سحبت من الماكينة والفلوس مطلعتش بس اتخصمت مني، أعمل إيه؟` — Expected `CN-01, CN-02`, got `CN-02, CN-03, CN-F01`. `CN-01` has short text (`تسجيل بيانات الشكوى كاملة`) with sub-items, so `CN-03`/`CN-F01` outranked it.
6. **`Q38` (`dev`, `CARD_LOST_STOLEN`, `R@3=0.750`, `MRR=1.000`):** `العميل بيبلغ عن سرقة الفيزا...` — Expected 4 items (`LS-01, LS-02, LS-V01, OVERRIDE::G-VERIFY`), got 3 of 4 in top-3 (`LS-02, OVERRIDE::G-VERIFY, LS-01`).
7. **`Q01` (`dev`, `LOAN_INSTALLMENT`, `R@3=1.000`, `MRR=0.333`, `Route@1=ATM_DEPOSIT_NOT_REFLECTED`):** `هو انا ممكن اشوف قسطي كام الشهر ده من الابلكيشن ولا لازم اكلمكم؟` — Colloquial `الابلكيشن` didn't match `تطبيق البنك` as strongly as other chunks; `LI-F01` ranked 3rd in-category.
8. **`Q05` (`test`, `LOAN_INSTALLMENT`, `R@3=1.000`, `Route@1=GLOBAL`):** `قبل ما أقول للعميل تفاصيل قسطه أراجع إيه على السيستم الأول؟` — Routed to `GLOBAL` (`G-VERIFY`: verify identity before disclosing data), which is semantically reasonable even though the expected category was `LOAN_INSTALLMENT` (`LI-01`).
9. **`Q18` (`test`, `LOAN_INSTALLMENT_DUE_DATE`, `R@3=1.000`, `Route@1=CC_PAYMENT_DUE_DATE`):** `محتاج أعرف قسطي بينزل يوم كام بالظبط كل شهر` — Routed to `CC_PAYMENT_DUE_DATE` because both categories share due-date / monthly schedule vocabulary.
10. **`Q35` (`test`, `CARD_ISSUANCE`, `R@3=1.000`, `Route@1=CARD_LOST_STOLEN`):** `عايز أطلع بدل فاقد أو أجدد كارت، أعمل ده من التليفون؟` — Routed to `CARD_LOST_STOLEN` because `بدل فاقد` appears in both `CARD_LOST_STOLEN` aliases/items and `CARD_ISSUANCE` (`CI-F04`).

## 5. Surprises & Observations

1. **`Maj@5` (`0.690`) is noticeably lower than `Route@1` (`0.810`) on `test` (Variant C):** For `CC_OUTSTANDING_BALANCE`, `Route@1` was `0.667` while `Maj@5` was `0.000`. Top-5 hits often split across closely related pairs (`CC_OUTSTANDING_BALANCE` vs `CC_PAYMENT_DUE_DATE`, `ATM_DEPOSIT_NOT_REFLECTED` vs `ATM_CASH_NOT_DISPENSED`, `CARD_LOST_STOLEN` vs `CARD_ISSUANCE`), allowing a rival category with more chunks to win majority vote even when the top-1 hit was right. **Recommendation:** use `Route@1` (or score-weighted voting) rather than unweighted `Maj@5` for fallback routing.
2. **Adding prefix + questions + aliases (`Variant C`) gave a huge routing boost:** `Route@1` on `test` jumped from `0.643` (Variant A) to `0.786` (Variant B) to `0.810` (Variant C), while also lifting `R@1` (`0.655` -> `0.774`) and `MRR` (`0.862` -> `0.927`).
3. **Zero-leakage Egyptian-dialect phrasing works well with `BAAI/bge-m3`:** Even with 0 4-gram overlap, `R@3` reached `0.952` on `test` and `0.958` on `dev`.

## 6. KB Issues & Assumptions

- **KB Issues:** Logged in [KB_ISSUES.md](file:///d:/call-center-qa/ai/kb/KB_ISSUES.md) (`DN-F04` `status: general` excluded; `LR-F11` app name noted before user updated `kb_version` to `2026-12-28.2`).
- **Assumptions:** `get_sop_bundle()` loads directly from `raqeeb_kb.yaml` (so category-level `registered_phone_required`, `verification_profile`, and `excluded_ids` are preserved); `override` chunks format `text` as `{global_step}: {behavior}` with `item_id = OVERRIDE::{global_step}` and `status = null`.
- **Not done:** `sample_tickets.csv` sanity check (file not present in `ai/kb/`).
