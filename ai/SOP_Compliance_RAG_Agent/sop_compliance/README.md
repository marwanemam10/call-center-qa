# Agent 1: SOP Compliance Judge (`ai/agents/sop_compliance`)

Evaluates employee adherence to bank SOP checklists from diarized call transcripts (`AgentInput`) using a swappable LLM client and deterministic Python guardrails.

## Module Structure

- `models.py` — Pydantic output contract (`ComplianceResult`, `ItemComplianceResult`, `EvidenceQuote`, `SubItemResult`, `ExtraFactResult`, `OrderCheckResult`).
- `prompts/system_v1.md` — English QA reviewer system prompt with Egyptian Arabic comprehension (`PROMPT_VERSION = "v1"`).
- `verify.py` — Deterministic guardrails: Arabic text normalization, quote verification, checklist completeness, Arabic number-word comparison against KB `values`, chronological `turn_index` order checks, and call-level `needs_review` triggers.
- `agent.py` — `run_agent1(agent_input, llm_client=None)` entry point, `EnvLLMClient` (reads `.env`), 1-retry validation loop, safe `cannot_evaluate` fallback, and secret-free JSONL run logging (`logs/runs.jsonl`).
- `tests/` — Offline `pytest` suite using a fake LLM client.

## Configuration (`.env`)

Set your LLM provider and key in the repo-root `.env` (never commit secrets):

```env
RAQEEB_LLM_PROVIDER=gemini
RAQEEB_LLM_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=your_key_here
```

Supported `RAQEEB_LLM_PROVIDER` values: `gemini`, `openai`, `deepinfra`.

## Usage

```python
from ai.rag.pipeline import prepare_agent_input
from ai.agents.sop_compliance import run_agent1

agent_input = prepare_agent_input("ai/demo/samples/call-1.json")
result = run_agent1(agent_input)
print(result.eval_status, result.review_reasons)
```

## Running Offline Tests

```powershell
.venv\Scripts\python.exe -m pytest ai/agents/sop_compliance/tests/ -v
```
