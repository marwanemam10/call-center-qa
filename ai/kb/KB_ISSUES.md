# Known KB Issues (Read-Only Log)

Per project rules, `ai/kb/raqeeb_kb.yaml` is not edited directly. Any issues spotted are logged here:

1. **App name in `LOAN_REQUIREMENTS` (`LR-F11`)**:
   - `LR-F11` mentions `تطبيق ALEXBANK Mobile Banking`, while `bank_ar` and all Arabic bank references in `raqeeb_kb.yaml` (`bank_ar`, `CA-02`, `CA-F03`, `AW-02`, `PA-03`, `CN-F01`) consistently use `بنك رقيب` (there is no occurrence of `الإسكندرية` in `raqeeb_kb.yaml`).
2. **Excluded item `ATM_DEPOSIT_NOT_REFLECTED` (`DN-F04`)**:
   - `status: general` (intentionally excluded from `kb_chunks.jsonl`, logged in `kb_excluded.jsonl`), already tracked in `open_items` (`OI-06`).
