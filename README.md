# RAQEEB — AI-Powered Call Center Quality Assurance System

An AI-powered Call Center Quality Assurance (QA) system built with **FastAPI**, **PostgreSQL**, **SQLAlchemy / Alembic**, **LangGraph**, **Redis**, and **Multi-Agent AI Workflows** tailored for **Egyptian Arabic** call transcription and quality evaluation.

---

## Project Structure

```text
call-center-qa/
├── ai/                         # AI pipelines, audio processing, agents, prompts & QA logic
│   ├── agents/
│   │   ├── models/
│   │   │   └── audio_agents/   # ASR & audio agent model wrappers (e.g. audio_models.py)
│   │   └── prompts/
│   │       ├── audio_prompts/  # Prompts for Gemini & Whisper ASR pipelines
│   │       └── supervisor.md   # Supervisor agent prompt
│   ├── audio/
│   │   └── ASR/                # Core Speech-to-Text pipeline
│   │       ├── preprocessing.py# Audio loading, validation & format conversion
│   │       ├── transcription.py# STT calls (Gemini + Groq Whisper)
│   │       ├── alignment.py    # Aligning Gemini text with Whisper word timestamps
│   │       └── schemas.py      # Pydantic schemas for ASR inputs/outputs
│   ├── rag/                    # Knowledge base ingestion, embeddings & policy retrieval
│   ├── scoring/                # QA rubric scoring & weighted evaluation calculations
│   ├── sentiment_analysis/     # Customer/agent sentiment & tone analysis
│   ├── supervisor/             # Multi-agent orchestration / supervisor logic
│   └── ticket_validation/      # Comparing call transcripts against logged tickets
│
├── audio_testing/              # Local playground for testing STT models & audio samples
│   ├── audio/                  # Sample call recordings (call1.wav, call2.wav, call3.wav)
│   └── test_whisper.py         # CLI tool to test Groq, Gemini, OpenAI, or Hybrid STT
│
├── backend/                    # FastAPI backend, database & background workers
│   ├── alembic/                # Database migrations (Alembic)
│   │   ├── versions/           # Migration scripts (e.g. initial schema)
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/                # FastAPI routers / HTTP endpoints
│   │   ├── core/               # App configuration (config.py) & timezone utilities (time.py)
│   │   ├── db/                 # SQLAlchemy engine, session & base model
│   │   ├── langgraph/          # LangGraph workflow & background job processing
│   │   │   ├── state.py        # Shared graph state definition
│   │   │   ├── nodes.py        # Individual workflow node functions
│   │   │   ├── routing.py      # Conditional edge routing logic
│   │   │   ├── graph.py        # Compiled StateGraph definition
│   │   │   └── redis_worker.py # Background worker consuming Redis jobs
│   │   ├── models/             # SQLAlchemy ORM models (users, calls, transcripts,
│   │   │                       # tickets, evaluations, reports, shifts, selection, etc.)
│   │   ├── schemas/            # Pydantic request/response schemas for the API
│   │   ├── services/           # Business logic connecting API, DB & AI workflows
│   │   └── main.py             # FastAPI application entry point
│   ├── docs/
│   │   └── Database_Setup_Guide.md  # Step-by-step PostgreSQL & Alembic setup guide
│   ├── tests/                  # Backend unit & integration tests
│   ├── .env.example            # Template for environment variables (copy to .env)
│   ├── alembic.ini             # Alembic configuration
│   └── requirements.txt        # Python dependencies for backend & AI APIs
│
├── docs/                       # Project documentation
│   ├── api/                    # API contracts & endpoint documentation
│   ├── architecture/           # System design diagrams & workflow documentation
│   └── Raqeeb Bank Critical STT Reference.txt  # Domain terminology & STT reference
│
├── frontend/                   # Frontend web application (QA Dashboard)
│   ├── public/                 # Static assets
│   └── src/                    # UI source code
│
├── scripts/                    # Utility scripts (DB seeding, RAG indexing, helpers)
└── tests/                      # End-to-end / cross-module project tests
```

---

## Key Folder Responsibilities

| Folder | Purpose |
|---|---|
| `backend/app/api/` | HTTP endpoints (FastAPI routers) for calls, evaluations, tickets, reports, and auth. |
| `backend/app/core/` | Environment settings (`pydantic-settings`), timezone rules (`Africa/Cairo`), and shared utilities. |
| `backend/app/db/` | Database connection, session factory, and declarative base. |
| `backend/app/models/` | SQLAlchemy ORM tables representing the database schema. |
| `backend/app/schemas/` | Pydantic models for validating API requests and shaping responses. |
| `backend/app/services/` | Business logic layer keeping route handlers clean. |
| `backend/app/langgraph/` | Multi-step QA pipeline orchestration using LangGraph and Redis background workers. |
| `backend/alembic/` | Schema versioning and migrations for PostgreSQL. |
| `ai/audio/ASR/` | Hybrid Speech-to-Text pipeline: **Gemini** (`gemini-3.5-transcribe`) for accurate Egyptian Arabic text + **Groq Whisper** (`whisper-large-v3`) for word-level timestamps. |
| `ai/agents/` | AI agent definitions, model wrappers, and versioned prompts. |
| `ai/rag/` | Retrieval-Augmented Generation over bank policies and QA rubrics. |
| `ai/scoring/` | Deterministic scoring logic and weighted QA calculations. |
| `ai/sentiment_analysis/` | Tone, emotion, and sentiment analysis for calls. |
| `ai/ticket_validation/` | Validating ticket categories/summaries against actual call transcripts. |
| `ai/supervisor/` | Supervisor coordination across specialized QA agents. |
| `audio_testing/` | Standalone CLI scripts and sample recordings for testing ASR accuracy before integration. |
| `frontend/` | QA Dashboard UI for uploading calls, viewing transcripts, scores, and reports. |
| `docs/` | API documentation, architecture diagrams, and domain STT references. |
| `scripts/` | One-off helper scripts (seeding, indexing, local tooling). |
| `tests/` | Project-wide end-to-end tests. |

---

## Getting Started

### 1. Create & Activate a Virtual Environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
pip install -r backend/requirements.txt
```

### 3. Configure Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in your values:

```env
APP_NAME=Call Center QA API
APP_VERSION=0.1.0
APP_ENV=development
DEBUG=true
HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

BUSINESS_TIMEZONE=Africa/Cairo
WEEK_START_DAY=sunday

DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/raqeeb_db
DB_ECHO=false
DEFAULT_QC_SCORE_THRESHOLD=50.0

# AI API Keys (for ASR testing & agents)
GROQ_API_KEY=your_groq_api_key
GEMINI_API_KEY=your_gemini_api_key
```

> **Note:** Never commit `backend/.env` or real API keys to Git.

### 4. Database Setup

See [`backend/docs/Database_Setup_Guide.md`](backend/docs/Database_Setup_Guide.md) for PostgreSQL setup and running Alembic migrations.

### 5. Run the Backend API

```powershell
cd backend
uvicorn app.main:app --reload
```

- API Root: `http://localhost:8000/`
- Health Check: `http://localhost:8000/health`
- Interactive Docs (Swagger): `http://localhost:8000/docs`

### 6. Test the Hybrid ASR Pipeline

```powershell
python audio_testing/test_whisper.py "audio_testing/audio/call2.wav"
```

Supported providers: `--provider hybrid` (default), `--provider gemini`, `--provider groq`, `--provider openai`.

---

## AI / RAG Layer

The RAG and checklist preparation layer (`ai/kb/`, `ai/rag/`, `ai/demo/`) builds deterministic SOP checklists and retrieves candidate evidence/facts for Agent 1. See [`ai/README.md`](ai/README.md) for setup, commands, `AgentInput` schema, and hand-over details.

---

## Notes on Branches & Git Hygiene

- Do **not** commit `.env`, virtual environments, `__pycache__`, or temporary audio recordings unless explicitly intended.
- Keep pull requests focused on a single feature or folder area when possible.
