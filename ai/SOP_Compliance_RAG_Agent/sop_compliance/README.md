# Agent 1: SOP Compliance Judge (`ai/SOP_Compliance_RAG_Agent/sop_compliance`)

Evaluates employee adherence to bank SOP checklists from diarized call transcripts (`AgentInput`) using a swappable LLM client and deterministic Python guardrails.

## Module Structure

- `schemas.py` — Pydantic output contract (`ComplianceResult`, `ItemComplianceResult`, `EvidenceQuote`, `SubItemResult`, `ExtraFactResult`, `OrderCheckResult`).
- `../../agents/prompts/sop_compliance_prompts/system_v1.md` — English QA reviewer system prompt with Egyptian Arabic comprehension (`PROMPT_VERSION = "v1"`).
- `verify.py` — Deterministic guardrails: Arabic text normalization, quote verification, checklist completeness, Arabic number-word comparison against KB `values`, chronological `turn_index` order checks, and call-level `needs_review` triggers.
- `agent.py` — `run_agent1(agent_input, llm_client=None)` entry point, `EnvLLMClient` (reads `.env`), 1-retry validation loop, safe `cannot_evaluate` fallback, and secret-free JSONL run logging (`logs/runs.jsonl`).
- `tests/agents/tests_sop_compliance/` — Offline `pytest` suite using a fake LLM client.

## Configuration (`.env`)

Set your LLM provider, key, and optional Agent 1 settings in the repo-root `.env` (never commit secrets):

```env
RAQEEB_LLM_PROVIDER=gemini
RAQEEB_LLM_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=your_key_here
RAQEEB_AGENT1_MIN_CONFIDENCE=0.6
RAQEEB_AGENT1_LOG_DIR=ai/SOP_Compliance_RAG_Agent/sop_compliance/logs
```

Supported `RAQEEB_LLM_PROVIDER` values: `gemini`, `openai`, `deepinfra`.
`RAQEEB_AGENT1_LOG_DIR` defaults to `ai/SOP_Compliance_RAG_Agent/sop_compliance/logs` (git-ignored, contains full transcripts/outputs).

## Usage

```python
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import prepare_agent_input
from ai.SOP_Compliance_RAG_Agent.sop_compliance import run_agent1

agent_input = prepare_agent_input(
    "ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.json",
    category="Loans",
    subcategory="Loan Installment",
)
result = run_agent1(agent_input)
print(result.call_id, result.employee_id, result.eval_status, result.review_reasons)
```

## Running Offline Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/agents/tests_sop_compliance/ -v
```
