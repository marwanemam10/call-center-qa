# Known KB Issues (Read-Only Log)

Per project rules, `ai/kb/raqeeb_kb.yaml` is not edited directly. Any issues spotted are logged here:

1. **[RESOLVED in `2026-12-28.2`] App name in `LOAN_REQUIREMENTS` (`LR-F11`)**:
   - `LR-F11` now references `تطبيق RAQEEBBANK Mobile Banking`, matching `بنك رقيب`.
2. **Excluded item `ATM_DEPOSIT_NOT_REFLECTED` (`DN-F04`)**:
   - `status: general` (intentionally excluded from `kb_chunks.jsonl`, logged in `kb_excluded.jsonl`), already tracked in `open_items` (`OI-06`).
