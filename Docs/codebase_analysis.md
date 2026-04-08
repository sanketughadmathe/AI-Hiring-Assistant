# AI Hiring Assistant — Comprehensive Codebase Analysis

> **Project**: [AI-Hiring-Assistant](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant)
> **Author**: Sanket Ughadmathe
> **Analyzed**: April 2026 | **Branch**: `Sanket` (active development)

---

## I. Project Overview & Purpose

### 1. Primary Purpose
AI Hiring Assistant is a **multi-agent AI recruitment system** that automates end-to-end hiring workflows. It uses Google's Agent Development Kit (ADK) to orchestrate specialized sub-agents powered by **Gemini 2.5 Flash**, with data persisted in **Google AlloyDB** (PostgreSQL-compatible).

### 2. Main Functionalities
| Feature | Description |
|---------|-------------|
| **JD Generation & Bias Detection** | AI-generated job descriptions with automatic bias analysis (gender, age, cultural, disability, exclusionary) |
| **Candidate Pipeline Management** | Full lifecycle tracking: `Applied → Screening → Interview → Offer → Hired/Rejected` |
| **AI-Powered Resume Screening** | Gemini-based signal extraction + pgvector semantic search + deterministic weighted scoring |
| **Interview Scheduling** | Google Calendar integration with automatic Google Meet links |
| **Email Communication** | Automated templated emails via Gmail API for status changes, interview notifications |
| **Analytics Dashboard** | Aggregated metrics, pipeline visualization, skill gap analysis, hours-saved estimates |
| **Web UI** | Static SPA frontend served by the same FastAPI backend |

### 3. Target Audience
Small to mid-sized startups and tech teams **without dedicated ATS tooling** — the project replaces disconnected recruitment tools with a single conversational interface.

### 4. Architecture

```mermaid
graph TD
    R[Recruiter / Web UI] --> API[FastAPI + Uvicorn]
    API --> PA[Primary Agent<br/>Orchestrator]
    PA --> JD[JD Agent]
    PA --> CA[Candidate Agent]
    PA --> SA[Screening Agent]
    PA --> SC[Schedule Agent]
    PA --> EA[Email Agent]
    JD --> DB[(AlloyDB<br/>PostgreSQL)]
    CA --> DB
    SA --> DB
    SA --> Gemini[Gemini 2.5 Flash<br/>Vertex AI]
    SA --> PGV[pgvector<br/>Resume Chunks]
    SC --> GCal[Google Calendar<br/>MCP/API]
    EA --> Gmail[Gmail API]
    SC --> Gmail
    JD --> Gemini
```

The system follows an **orchestrator-with-delegates** pattern: the `primary_agent` receives all user messages, determines intent, and delegates to the appropriate specialized sub-agent. Each sub-agent has its own tools (database operations, API calls) and system prompt.

---

## II. Technology Stack & Dependencies

### 1. Python Version
- **Requires**: `>=3.12` (specified in [pyproject.toml](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/pyproject.toml#L6))
- **Docker image**: `python:3.13-slim` (both build and runtime stages)

### 2. Major Frameworks

| Framework | Role | File |
|-----------|------|------|
| **FastAPI** (`>=0.135.3`) | REST API server, SPA hosting, CORS, lifecycle management | [main.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/main.py) |
| **Google ADK** (`>=1.28.0`) | Multi-agent orchestration framework (`Agent`, `InMemoryRunner`, `App`) | [agents/](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/agents/) |
| **MCP** (`>=1.2.0`) | Model Context Protocol for Google Workspace tool integration | [mcp_servers/](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/mcp_servers/) |

### 3. Key External Libraries

| Library | Purpose | Version |
|---------|---------|---------|
| `asyncpg` | Async PostgreSQL driver (connection pool, raw SQL) | `>=0.31.0` |
| `sqlalchemy[asyncio]` | ORM models (for type hints/schema reference, not primary query layer) | `>=2.0.48` |
| `pydantic-settings` | Configuration via env vars / `.env` files | `>=2.13.1` |
| `google-api-python-client` | Google Calendar + Gmail REST APIs | `>=2.118.0` |
| `google-auth-oauthlib` | OAuth2 flow for Google Workspace credentials | `>=1.2.0` |
| `google-genai` (via ADK) | Gemini model calls (embeddings, structured output) | Bundled with ADK |
| `pypdf` | Server-side PDF resume text extraction | `>=5.1.0` |
| `email-validator` | RFC-compliant email validation with domain allowlists | `>=2.0.0` |
| `pytest` + `pytest-asyncio` | Testing (dev dependency) | `>=9.0.2` / `>=1.3.0` |

### 4. External Services

| Service | Type | Purpose |
|---------|------|---------|
| **Google AlloyDB** (production) / **PostgreSQL + pgvector** (local) | Database | Primary data store for all entities |
| **Gemini 2.5 Flash** via Vertex AI | LLM | Screening signal extraction, JD polish, bias analysis, agent reasoning |
| **Google Calendar API** | Third-party API | Interview event creation with Google Meet |
| **Gmail API** | Third-party API | Automated candidate email notifications |
| **pgvector extension** | Database extension | Resume chunk embeddings + cosine similarity search |

Database driver: `asyncpg` with a connection pool (2–10 connections). Docker Compose uses `pgvector/pgvector:pg17` image.

---

## III. Codebase Structure & Organization

### 1. Directory Structure

```
AI-Hiring-Assistant/
├── src/hiring_assistant/           # Main application package
│   ├── main.py                     # FastAPI entry point + ADK runner lifecycle
│   ├── config.py                   # Pydantic Settings (env-based config)
│   ├── agents/                     # ADK Agent definitions (5 sub-agents + orchestrator)
│   │   ├── primary_agent.py        # Orchestrator — delegates to sub-agents
│   │   ├── jd_agent.py             # Job description creation/management
│   │   ├── candidate_agent.py      # Candidate pipeline management
│   │   ├── screening_agent.py      # AI resume screening + ranking
│   │   ├── schedule_agent.py       # Interview scheduling (Calendar MCP)
│   │   └── email_agent.py          # Gmail communication (Gmail MCP)
│   ├── tools/                      # Agent tool functions (DB operations)
│   │   ├── job_tools.py            # CRUD for jobs table + bias integration
│   │   ├── candidate_tools.py      # CRUD for candidates + pipeline + email templates
│   │   ├── screening_tools.py      # Screen/rank/semantic-search wrappers
│   │   ├── interview_tools.py      # Interview logs + slot availability + email
│   │   └── communication_tools.py  # Communication logging
│   ├── services/                   # Business logic services
│   │   ├── candidate_screening.py  # Screening pipeline (Gemini + pgvector + scoring)
│   │   ├── resume_embeddings.py    # Chunk/embed/retrieve resume vectors
│   │   ├── jd_bias.py              # JD bias analysis via Gemini
│   │   ├── jd_polish.py            # AI JD refinement
│   │   ├── analytics.py            # Dashboard aggregation queries
│   │   └── pdf_resume.py           # pypdf text extraction
│   ├── api/
│   │   └── routes.py               # All REST API endpoints (974 lines)
│   ├── db/
│   │   ├── connection.py           # asyncpg pool management
│   │   ├── models.py               # SQLAlchemy ORM models (reference)
│   │   ├── ensure_schema.py        # Auto-apply migrations at startup
│   │   ├── seed.py                 # Sample data seeding script
│   │   └── migrations/             # 6 SQL migration files
│   ├── mcp_servers/
│   │   ├── google_workspace_server.py  # FastMCP server (Calendar + Gmail)
│   │   └── workspace_stdio.py     # Stdio connection params for ADK
│   ├── integrations/
│   │   └── gmail_client.py         # OAuth2 credentials + Gmail send
│   ├── validation/
│   │   └── candidate_fields.py     # Email/phone validation logic
│   └── prompts/                    # System prompts for each agent
│       ├── primary_prompt.py
│       ├── jd_prompt.py
│       ├── candidate_prompt.py
│       ├── screening_prompt.py
│       ├── schedule_prompt.py
│       └── email_prompt.py
├── frontend/                       # Static SPA (HTML + CSS + JS)
│   ├── index.html                  # ~33KB single-page app
│   ├── style.css                   # ~54KB stylesheet
│   └── app.js                      # ~93KB application logic
├── tests/                          # Test suite
│   ├── conftest.py                 # Shared fixtures (pool cleanup, migration guards)
│   ├── test_jd_bias.py             # Unit tests for bias normalization
│   ├── test_screening_pipeline.py  # Unit tests for screening decisions
│   ├── test_screening_scoring.py   # Scoring formula tests
│   ├── test_api_post_jobs.py       # Integration tests for job endpoints
│   └── ... (12 test files total)
├── scripts/                        # Utility scripts
│   ├── apply_screening_migration.sh
│   ├── cleanup_test_jobs.py
│   └── test_workflows.py
├── Docs/                           # Documentation
│   ├── PRD.md                      # Product Requirements Document
│   ├── TODO.md                     # Task tracking
│   ├── alloydb_setup.md            # AlloyDB provisioning guide
│   ├── cloud_run_deployment.md     # Cloud Run deployment guide
│   ├── OAuth_Setup_Guide.md        # Google API OAuth setup
│   └── implementation_plan.md      # Feature implementation plan
├── Dockerfile                      # Multi-stage production build
├── docker-compose.yml              # Local PostgreSQL + pgvector
├── pyproject.toml                  # Project metadata + dependencies
└── .env.example                    # Environment variable template
```

### 2. Naming Conventions
- **Modules**: `snake_case.py` — descriptive names like `candidate_screening.py`, `resume_embeddings.py`
- **Agents**: `{domain}_agent.py` → exports a `{domain}_agent` instance
- **Tools**: `{domain}_tools.py` → exports async functions used as ADK tools
- **Prompts**: `{domain}_prompt.py` → exports `{DOMAIN}_AGENT_SYSTEM_PROMPT` string constants

### 3. Main Entry Points
| Entry Point | Purpose |
|-------------|---------|
| [src/hiring_assistant/main.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/main.py) | FastAPI app with ADK runner (production entry) |
| [main.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/main.py) | Placeholder hello-world (not used in production) |
| `uvicorn hiring_assistant.main:app` | Actual command to start the server |
| `python -m hiring_assistant.db.seed` | Seed database with sample data |

### 4. Design Patterns

| Pattern | Implementation |
|---------|---------------|
| **Orchestrator / Delegator** | `primary_agent` delegates to 5 sub-agents based on user intent |
| **Repository** (informal) | Tool functions (`job_tools.py`, `candidate_tools.py`) act as data-access layers |
| **Singleton** | `Settings()` singleton in [config.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/config.py#L92); module-level `_pool` in [connection.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/db/connection.py#L34) |
| **Strategy** | Deterministic scoring formula in `candidate_screening.py` (weighted blend of 4 components) |
| **Template Method** | `_status_change_email()` builds per-status email templates from a lookup dict |
| **Background Task** | FastAPI `BackgroundTasks` for post-apply screening and resume reindexing |
| **Graceful Degradation** | Multiple try/except fallbacks for missing DB columns (supports incremental migrations) |

### 5. Configuration Management
- **Primary**: `.env` file loaded via `pydantic-settings` → `Settings` class in [config.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/config.py)
- **Template**: [.env.example](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/.env.example) documents all variables
- **Key variables**: `DATABASE_URL`, `GOOGLE_API_KEY` (optional on Cloud), `GCP_PROJECT_ID`, `GCP_REGION`, `CALENDAR_MCP_URL`, `GMAIL_MCP_URL`, `CANDIDATE_EMAIL_ALLOWED_DOMAINS`
- **Secrets**: Google OAuth tokens in `token.json` / `credentials.json` (file-based, copied into Docker image)

---

## IV. Core Logic & Key Modules

### 1. Core Components

#### Screening Pipeline ([candidate_screening.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/services/candidate_screening.py))
The most complex module — **703 lines**. Implements:
1. **Resume reindexing**: Chunks resume text → embeds via Gemini → stores in `resume_chunks` (pgvector)
2. **Vector retrieval**: Queries pgvector for top-k semantically similar chunks to the JD
3. **LLM signal extraction**: Sends job + resume + retrieved excerpts to Gemini → gets `ScreeningSignals` (structured JSON)
4. **Deterministic scoring**: `final_score = 100 × (0.40×skill + 0.25×exp + 0.15×project + 0.20×semantic)`
5. **Decision mapping**: `≥75 → SHORTLIST`, `≥50 → MAYBE`, `<50 → REJECT`
6. **Pipeline auto-update**: Optionally syncs candidate status and sends templated email
7. **DB upsert**: Stores all results in `candidate_screenings` with conflict resolution

#### Resume Embeddings ([resume_embeddings.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/services/resume_embeddings.py))
- Chunks text with configurable `max_chars=1200`, `overlap=200`
- Uses `gemini-embedding-001` model with `output_dimensionality=768`
- Embeds in batches of 16
- Stores vectors in `resume_chunks` table (pgvector `vector(768)`)
- Retrieves via cosine distance operator (`<=>`)
- HNSW index for fast approximate nearest neighbor search

#### JD Bias Analysis ([jd_bias.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/services/jd_bias.py))
- Analyzes JDs for gender, age, cultural, disability, and exclusionary bias
- Uses Gemini structured JSON output with `JdBiasResult` schema
- Returns a 0-100 bias score + flagged phrases with suggestions
- Safe wrapper (`analyze_jd_bias_safe`) never raises — falls back to neutral results

### 2. Data Flow — Typical Candidate Apply Request

```mermaid
sequenceDiagram
    participant UI as Web UI / Chat
    participant API as FastAPI Routes
    participant CT as candidate_tools
    participant DB as AlloyDB
    participant BG as BackgroundTask
    participant RE as resume_embeddings
    participant CS as candidate_screening
    participant Gem as Gemini 2.5 Flash
    participant Gmail as Gmail API

    UI->>API: POST /candidates {name, email, job_id}
    API->>CT: insert_candidate_record()
    CT->>DB: INSERT INTO candidates
    API->>BG: queue screen_candidate_apply_background()
    API-->>UI: 201 {candidate_id}
    BG->>CS: run_screening(candidate_id, job_id)
    CS->>RE: reindex_candidate_resume()
    RE->>Gem: embed resume chunks
    RE->>DB: INSERT INTO resume_chunks
    CS->>RE: embed_query_text(job_text)
    CS->>DB: SELECT top-k chunks (pgvector)
    CS->>Gem: extract screening signals
    CS->>DB: UPSERT candidate_screenings
    CS->>CT: update_status() if auto-pipeline enabled
    CT->>DB: UPDATE candidates SET status
    CT->>Gmail: send templated email
```

---

## V. Data Management & Models

### 1. Data Persistence
All data is persisted in **AlloyDB** (PostgreSQL-compatible) using `asyncpg` for direct async SQL. The database connection is managed via a module-level pool in [connection.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/db/connection.py).

### 2. Database Tables (6 tables across 6 migrations)

| Table | Migration | Purpose |
|-------|-----------|---------|
| `jobs` | 001 | Job postings with bias analysis fields |
| `candidates` | 001 + 002 | Candidate profiles with resume_text |
| `communications` | 001 | Email/message logs |
| `interview_logs` | 001 | Scheduled interview records |
| `candidate_screenings` | 002 | AI screening results (scores, signals) |
| `resume_chunks` | 003 | pgvector embeddings for semantic search |

### 3. ORM Models
SQLAlchemy models in [models.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/db/models.py) define `Job`, `Candidate`, `Communication`, and `InterviewLog` with relationships. However, **the ORM is used primarily for type reference** — actual queries use raw `asyncpg` SQL throughout the codebase.

### 4. Migration Strategy
- **6 incremental SQL files** in `db/migrations/` (numbered `001` through `006`)
- Applied manually via `psql -f` or automatically at startup via [ensure_schema.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/db/ensure_schema.py)
- All migrations use `CREATE TABLE IF NOT EXISTS` and `ADD COLUMN IF NOT EXISTS` for idempotency
- Docker Compose mounts migrations to `/docker-entrypoint-initdb.d` for auto-init

### 5. Raw SQL Usage
The project uses **100% raw SQL via asyncpg** for all database operations. No ORM query layer is used at runtime. This includes parameterized queries with `$1::uuid` style placeholders throughout `tools/`, `services/`, and `api/routes.py`.

---

## VI. APIs & Interfaces

### 1. REST API Endpoints

The API is defined in [routes.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/api/routes.py) (974 lines):

| Method | Endpoint | Functionality |
|--------|----------|---------------|
| `GET` | `/health` | Health check |
| `GET` | `/api` | Machine-readable API overview |
| `POST` | `/run` | **Chat** — send message to primary agent (ADK runner) |
| `GET` | `/jobs` | List all jobs (text format) |
| `GET` | `/jobs/data` | List jobs as JSON for forms/dropdowns |
| `POST` | `/jobs` | Create job with AI bias analysis |
| `GET` | `/jobs/{id}` | Full job detail with bias info |
| `PATCH` | `/jobs/{id}` | Update job status |
| `DELETE` | `/jobs/{id}` | Delete job |
| `POST` | `/jd/polish` | AI-refine JD text (stateless, no DB write) |
| `POST` | `/candidates` | Create candidate with validation + background screening |
| `GET` | `/candidates/{id}` | Candidate profile with screening breakdown |
| `PATCH` | `/candidates/{id}` | Update candidate fields (resume triggers reindex) |
| `DELETE` | `/candidates/{id}` | Delete candidate (cascades) |
| `POST` | `/candidates/{id}/resume/pdf` | Upload PDF → extract text → reindex → screen |
| `POST` | `/candidates/{id}/resume/reindex` | Manual resume re-embedding |
| `GET` | `/pipeline` | Hiring pipeline (text) |
| `GET` | `/pipeline/data` | Pipeline JSON with screening scores |
| `GET` | `/jobs/{id}/screening/rank` | Screening shortlist for a job |
| `GET` | `/analytics/dashboard` | Aggregated analytics dashboard data |
| `GET` | `/candidate/{id}` | Legacy candidate detail endpoint |

**Request Validation**: Pydantic `BaseModel` subclasses with `Field` validation, `field_validator` decorators, and custom validators (email domain allowlist, phone format, status enums).

### 2. Authentication & Authorization

> [!WARNING]
> **No API authentication is implemented.** All endpoints are publicly accessible. The CORS middleware allows all origins (`allow_origins=["*"]`). This is appropriate for the hackathon/MVP stage but must be addressed before any production deployment with real data.

Google Workspace (Calendar/Gmail) uses **OAuth2** with file-based `credentials.json` + `token.json`.

### 3. External API Consumption
- **Gemini / Vertex AI**: Via `google.genai.Client` with optional API key or ADC. Used in `jd_bias.py`, `jd_polish.py`, `candidate_screening.py`, `resume_embeddings.py`
- **Google Calendar**: Via `googleapiclient.discovery.build("calendar", "v3")` in [google_workspace_server.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/mcp_servers/google_workspace_server.py)
- **Gmail**: Via `googleapiclient.discovery.build("gmail", "v1")` in [gmail_client.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/integrations/gmail_client.py)

---

## VII. Testing Strategy

### 1. Frameworks
- **pytest** (`>=9.0.2`) + **pytest-asyncio** (`>=1.3.0`)
- Config in `pyproject.toml`: `asyncio_mode = "auto"`

### 2. Test Types & Location
Tests are in [tests/](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/tests/) with **12 test files**:

| File | Type | Requires DB? |
|------|------|-------------|
| `test_jd_bias.py` | Unit (pure) | No |
| `test_jd_polish_unit.py` | Unit (pure) | No |
| `test_screening_pipeline.py` | Unit (pure) | No |
| `test_screening_scoring.py` | Unit (pure) | No |
| `test_screening_detail_for_api.py` | Unit (pure) | No |
| `test_status_change_email.py` | Unit (pure) | No |
| `test_mcp_calendar_meet.py` | Unit (pure) | No |
| `test_resume_embeddings.py` | Unit (pure) | No |
| `test_analytics_dashboard.py` | Integration | Yes |
| `test_api_post_jobs.py` | Integration | Yes |
| `test_agents/` | Directory | Yes |
| `test_api/` | Directory | Yes |

### 3. Execution
```bash
# Unit tests only (no DB needed)
pytest tests/test_jd_bias.py tests/test_screening_pipeline.py tests/test_screening_scoring.py -v

# All tests (requires DATABASE_URL)
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/hiring_assistant pytest tests/ -v
```

### 4. Test Coverage
- **Pure logic is well-covered**: Scoring formulas, decision mapping, bias normalization, email template selection
- **Integration tests exist** for job creation API and analytics
- **Gaps**: No end-to-end tests for the chat flow (`/run`), no mocking of Gemini calls, no frontend tests

### 5. CI/CD
No CI/CD pipeline configuration was found (no `.github/workflows/`, no `Jenkinsfile`, no `.gitlab-ci.yml`). Deployment appears to be manual via Docker build + Cloud Run deploy (documented in [cloud_run_deployment.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/cloud_run_deployment.md)).

---

## VIII. Documentation & Code Quality

### 1. README
The [README.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/README.md) contains:
- Overview and architecture diagram
- Tech stack table
- Quick start instructions (local + Docker)
- API endpoint reference
- Project structure tree

### 2. Additional Documentation
| Document | Content |
|----------|---------|
| [PRD.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/PRD.md) | Comprehensive 740-line Product Requirements Document |
| [alloydb_setup.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/alloydb_setup.md) | AlloyDB provisioning and configuration |
| [cloud_run_deployment.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/cloud_run_deployment.md) | Cloud Run deployment guide |
| [OAuth_Setup_Guide.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/OAuth_Setup_Guide.md) | Google API credentials setup |
| [implementation_plan.md](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/Docs/implementation_plan.md) | Feature implementation tracking |

### 3. Code Comments & Docstrings
- **Docstrings**: Present on all major functions and classes. Tool functions have detailed `Args:` and `Returns:` sections (required by ADK for tool descriptions that Gemini uses).
- **Module docstrings**: Every `.py` file has a module-level docstring explaining its purpose.
- **Inline comments**: Used judiciously for non-obvious logic (e.g., weight constants, migration fallbacks).

### 4. Linters & Formatters
No linter or formatter configuration was found (`pyproject.toml` has no `[tool.ruff]`, `[tool.black]`, or `[tool.flake8]` sections). No `.pre-commit-config.yaml` exists.

---

## IX. Development & Deployment Workflow

### 1. Local Setup
```bash
git clone https://github.com/your-username/AI-Hiring-Assistant.git
cd AI-Hiring-Assistant
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"      # or: uv sync
cp .env.example .env         # edit with credentials
docker compose up -d          # PostgreSQL + pgvector on port 5432
psql -f src/hiring_assistant/db/migrations/001_initial_schema.sql
uvicorn hiring_assistant.main:app --reload --host 0.0.0.0 --port 8080
```

### 2. Dependency Management
- **Primary**: `uv` (with `uv.lock` at 543KB)
- **Fallback**: Standard `pip install -e ".[dev]"` from `pyproject.toml`
- **Lock file**: `uv.lock` is present but gitignored (noted in `.gitignore`)

### 3. Docker Deployment
- **Multi-stage Dockerfile**: Builder stage (install deps with `uv sync`) → Runtime stage (slim image)
- **Docker Compose**: PostgreSQL 17 with pgvector, auto-runs migrations via init scripts
- **Production**: Cloud Run with `uvicorn` on port 8080, 1 worker
- **Health check**: Built into Dockerfile (`/health` endpoint)

### 4. Version Control
- **Git** with 4 branches: `main`, `Sanket` (active), `Mounika_Features`, `UI-update`
- **Branching**: Feature branches merged into `Sanket` → eventually to `main`
- **Commit convention**: Mix of conventional-ish (`feat:`, `fix:`) and descriptive messages

---

## X. Security, Performance & Scalability

### 1. Security Considerations

> [!CAUTION]
> Critical security items for production:

| Area | Current State | Risk |
|------|--------------|------|
| **API Auth** | None — all endpoints public | **High** |
| **CORS** | `allow_origins=["*"]` | Medium |
| **Secrets** | `token.json` and `credentials.json` baked into Docker image | **High** |
| **SQL Injection** | Protected — all queries use parameterized `$1` placeholders | ✅ Safe |
| **Input Validation** | Pydantic models + custom validators for email/phone | ✅ Good |
| **File Upload** | PDF header check + size limit (5 MiB) | ✅ Good |
| **Email Domain Allowlist** | Configurable `CANDIDATE_EMAIL_ALLOWED_DOMAINS` | ✅ Good |

### 2. Performance Considerations
- **Connection pool**: asyncpg pool (2-10 connections) — appropriate for single-worker Cloud Run
- **Background tasks**: Screening and reindexing run asynchronously via `BackgroundTasks`
- **HNSW index**: pgvector creates an HNSW index for approximate nearest neighbor queries
- **Caching**: Screening results cached in DB; re-screening requires `force_refresh=True`
- **No-cache headers**: Middleware prevents browser caching of API responses

### 3. Potential Bottlenecks
- **Gemini API latency**: Each screening requires 1-2 Gemini calls (signals + embeddings) — 2-10 seconds
- **`screen_all_candidates_for_job`**: Sequential processing of all candidates (no parallel batching)
- **Single uvicorn worker**: `--workers 1` in Dockerfile limits concurrency
- **Large `routes.py`**: 974 lines in a single file — harder to maintain and parse

### 4. Scalability Design
- **Cloud Run auto-scaling**: Scales to zero when idle, scales up on demand
- **Stateless sessions**: ADK `InMemoryRunner` means chat state is lost on pod restart
- **Database**: AlloyDB supports horizontal read replicas

---

## XI. Potential Challenges & Areas for Improvement

### 1. Overly Complex / Poorly Documented Areas

> [!WARNING]
> Areas needing attention:

- **[routes.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/api/routes.py)** (974 lines): This single file contains all endpoints, request/response models, and helper functions. Should be split into domain-specific route modules.
- **[candidate_tools.py](file:///Users/sanket/Documents/development/github/AI-Hiring-Assistant/src/hiring_assistant/tools/candidate_tools.py)** (838 lines): Mixes DB tools, email template generation, pipeline formatting, and record serialization. The `_status_change_email()` function alone is ~60 lines of HTML templating embedded in Python.
- **Migration fallback chains**: Functions like `_fetch_candidate_detail_row()` have 3-level `try/except UndefinedColumnError` chains to handle incremental migration states — fragile and hard to test.

### 2. Technical Debt
| Item | Description |
|------|-------------|
| **ORM unused at runtime** | SQLAlchemy models exist but all queries are raw SQL — dual maintenance burden |
| **Frontend monolith** | Single 93KB JS file, 54KB CSS, 33KB HTML with no build system or framework |
| **No migration runner** | Migrations applied via `psql` or at-startup DDL — no Alembic/versioning |
| **Hardcoded credentials path** | `token.json` / `credentials.json` via `os.path.exists()` — not 12-factor |
| **InMemoryRunner** | Chat sessions lost on restart; needs persistent session storage for production |
| **No rate limiting** | No rate limiting on `/run` or other endpoints |
| **Duplicate PRD content** | PRD.md contains the entire document twice |

### 3. Recommended Improvements

1. **Split `routes.py`** into `routes/jobs.py`, `routes/candidates.py`, `routes/chat.py`, `routes/analytics.py`
2. **Add API authentication** (OAuth2, API keys, or JWT)
3. **Set up CI/CD** with GitHub Actions (lint, test, build, deploy)
4. **Add linter/formatter** (Ruff recommended for Python 3.12+)
5. **Use Alembic** for proper migration versioning and rollbacks
6. **Move credentials** to Google Secret Manager (referenced in PRD but not implemented)
7. **Parallelize batch screening** — use `asyncio.gather()` for `screen_all_candidates_for_job`
8. **Add persistent sessions** (e.g., Redis or database-backed ADK session store)
9. **Frontend modernization** — adopt a build tool (Vite) and component framework

---

## XII. Error Handling & Logging

### 1. Error Handling Patterns

- **Agent tools** return error strings: `"Error: No candidate found with ID ..."` — no exceptions raised to the ADK agent
- **API routes** raise `HTTPException` with appropriate status codes (400, 404, 413, 422, 500, 502, 503)
- **Services** raise `ValueError` for expected failures (invalid input, missing data) — caught by callers
- **Graceful degradation**: `UndefinedColumnError` and `UndefinedTableError` are caught throughout to support incremental migrations
- **Safe wrappers**: `analyze_jd_bias_safe()` never raises — returns neutral defaults on failure

### 2. Logging
- **Library**: Python standard `logging` module
- **Configuration**: `LOG_LEVEL` env var (default `INFO`)
- **Usage**: `logger = logging.getLogger(__name__)` at module level in every service/tool file
- **Patterns**:
  - `logger.info()` for lifecycle events (pool init, ADK runner start)
  - `logger.warning()` for non-fatal issues (migration fallbacks, API failures)
  - `logger.exception()` for caught exceptions with full traceback
  - `logger.debug()` for ADK event streaming

### 3. Log Storage
- **Local**: stdout/stderr (via `PYTHONUNBUFFERED=1` in Docker)
- **Production**: Cloud Run captures stdout → **Google Cloud Logging** (mentioned in PRD tech stack)
- No structured logging (JSON) configured — plain text format

---

## Summary Statistics

| Metric | Value |
|--------|-------|
| **Python source files** | ~30 |
| **Total Python LOC** | ~6,000+ |
| **Frontend LOC** | ~3,700 (HTML/CSS/JS combined) |
| **SQL migration LOC** | ~200 |
| **Test files** | 12 |
| **API endpoints** | 20 |
| **Database tables** | 6 |
| **ADK agents** | 6 (1 orchestrator + 5 sub-agents) |
| **Agent tools** | ~25 functions |
| **Gemini model calls** | 4 services (screening, embeddings, bias, polish) |
