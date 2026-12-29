# RAQEEB Knowledge Base (`ai/kb/`)

## Files
- `raqeeb_kb.yaml`: Single source of truth for bank SOPs (global steps/pitfalls + 14 categories). **Do not change `category_id` or item `id` values.**
- `validate_kb.py`: Validates YAML schema, IDs, `src_q` references, and statuses.
- `seed_ticket_taxonomy.csv`: Reference mapping from ticket DB subcategories to `kb_key`.
- `KB_ISSUES.md`: Read-only log of open KB issues.

## Editing Workflow
1. Edit `raqeeb_kb.yaml` and bump `kb_version`.
2. Validate: `.venv\Scripts\python.exe ai/kb/validate_kb.py ai/kb/raqeeb_kb.yaml` (must be `0 errors`).
3. Rebuild chunks & index, then run tests — see [ai/README.md](../README.md#8-editing-the-knowledge-base-safely).
