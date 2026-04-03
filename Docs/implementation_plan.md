# Implementation Plan — AI Hiring Assistant

> Multi-agent AI recruitment system built on Google ADK + Gemini 2.5 Flash + AlloyDB, deployed on Cloud Run.

---

## ✅ Confirmed Decisions

| Decision | Choice |
|----------|--------|
| Database | **AlloyDB from Day 1** — direct `DATABASE_URL` connection (codelab pattern), Public IP for dev, Private IP for Cloud Run |
| DB Connectivity | Standard `asyncpg` pool via `DATABASE_URL` — no Cloud SQL Python Connector needed |
| Calendar MCP | `https://gcal.mcp.claude.com/mcp` via `MCPToolset` + `SseServerParams` |
| Gmail MCP | `https://gmail.mcp.claude.com/mcp` via `MCPToolset` + `SseServerParams` |
| ADK version | `google-adk>=1.28.0` (latest stable, managed via `uv`) |
| Package manager | `uv` (not pip) |
| Python | `>=3.13` |
| Conversations | **Stateful** via `session_id` — enables multi-turn context ("schedule *her* interview") |
| API auth | **Public** (`allUsers` invoker) for hackathon demo, IAM-ready for production |

---

## Proposed Project Structure

```
AI-Hiring-Assistant/
├── Docs/
│   ├── PRD.md
│   └── implementation_plan.md
├── src/
│   └── hiring_assistant/
│       ├── __init__.py
│       ├── main.py                    # FastAPI app entry point
│       ├── config.py                  # Pydantic BaseSettings (DATABASE_URL, etc.)
│       ├── db/
│       │   ├── __init__.py
│       │   ├── connection.py          # asyncpg pool via DATABASE_URL
│       │   ├── models.py              # SQLAlchemy ORM models
│       │   ├── seed.py                # Sample data seeder
│       │   └── migrations/
│       │       └── 001_initial_schema.sql
│       ├── agents/
│       │   ├── __init__.py
│       │   ├── primary_agent.py       # Root orchestrator
│       │   ├── jd_agent.py            # Job Description agent
│       │   ├── candidate_agent.py     # Candidate management agent
│       │   ├── schedule_agent.py      # Interview scheduling agent
│       │   └── email_agent.py         # Email communication agent
│       ├── tools/
│       │   ├── __init__.py
│       │   ├── job_tools.py           # create_job, get_job, update_job, list_jobs
│       │   ├── candidate_tools.py     # add_candidate, update_status, get_pipeline, get_candidate
│       │   ├── communication_tools.py # log_communication
│       │   └── interview_tools.py     # interview log helpers
│       ├── api/
│       │   ├── __init__.py
│       │   └── routes.py              # FastAPI routes (/run, /pipeline, /jobs, /candidate, /health)
│       └── prompts/
│           ├── primary_prompt.py
│           ├── jd_prompt.py
│           ├── candidate_prompt.py
│           ├── schedule_prompt.py
│           └── email_prompt.py
├── tests/
│   ├── __init__.py
│   ├── test_tools/
│   │   ├── test_job_tools.py
│   │   ├── test_candidate_tools.py
│   │   └── test_communication_tools.py
│   ├── test_agents/
│   │   └── test_primary_agent.py
│   └── test_api/
│       └── test_routes.py
├── Dockerfile                         # Cloud Run container
├── pyproject.toml                     # Dependencies managed by uv
├── uv.lock                            # Lock file (auto-generated)
├── .env.example                       # Env var template
├── .gitignore
└── README.md
```

---

## Epic 1 — Project Foundation & Infrastructure (Phase 1 / Day 1) ✅

> **Goal**: Establish the project skeleton, dependency management, database connectivity, and local development environment.

### Story 1.1 — Repository & Project Setup
| Task | Description | Status |
|------|-------------|--------|
| T-1.1.1 | Create folder structure (`src/hiring_assistant/`, `tests/`, `Docs/`) | ✅ |
| T-1.1.2 | Create `pyproject.toml` with dependencies via `uv`: `google-adk>=1.28.0`, `asyncpg>=0.31.0`, `sqlalchemy[asyncio]>=2.0.48`, `fastapi[standard]>=0.135.3`, `pydantic-settings` | ✅ |
| T-1.1.3 | Create `.env.example` with `DATABASE_URL`, `GOOGLE_API_KEY`, MCP URLs, etc. | ✅ |
| T-1.1.4 | Create `src/hiring_assistant/config.py` — Pydantic `BaseSettings` with `DATABASE_URL` | ✅ |
| T-1.1.5 | Update `.gitignore` for Python, env files, and IDE artifacts | ✅ |
| T-1.1.6 | Write comprehensive `README.md` with setup instructions | ✅ |

---

### Story 1.2 — Database Layer (AlloyDB)
| Task | Description | Status |
|------|-------------|--------|
| T-1.2.1 | Write SQL migration `001_initial_schema.sql` — 4 tables with CHECK constraints, indexes, auto-update triggers | ✅ |
| T-1.2.2 | Create `db/connection.py` — async pool via `asyncpg.create_pool(dsn=DATABASE_URL)` (codelab pattern) | ✅ |
| T-1.2.3 | Create `db/models.py` — SQLAlchemy ORM models for all 4 tables | ✅ |
| T-1.2.4 | Write `db/seed.py` — 3 sample jobs + 4 candidates | ✅ |
| T-1.2.5 | Verify Database connectivity end-to-end with a smoke test | ✅ |

---

### Story 1.3 — FastAPI Application Shell
| Task | Description | Status |
|------|-------------|--------|
| T-1.3.1 | Create `main.py` — FastAPI app with lifespan (DB pool init/teardown + health check) | ✅ |
| T-1.3.2 | Create `api/routes.py` — full endpoints: `/run` (stub), `/pipeline`, `/jobs`, `/candidate/{id}`, `/health` | ✅ |
| T-1.3.3 | Verify `uvicorn` dev server starts and endpoints return 200 | ✅ |

---

## Epic 2 — JD Agent & Candidate Agent (Phase 2 / Day 2)

> **Goal**: Build the first two sub-agents that interact with AlloyDB — job description management and candidate pipeline tracking.

### Story 2.1 — Job Tools (AlloyDB CRUD)
| Task | Description | Status |
|------|-------------|--------|
| T-2.1.1 | Implement `create_job(title, description, requirements)` → inserts into `jobs` table, returns job_id | ✅ |
| T-2.1.2 | Implement `get_job(job_id)` → retrieves single job by UUID | ✅ |
| T-2.1.3 | Implement `update_job(job_id, fields)` → updates title/description/requirements/status | ✅ |
| T-2.1.4 | Implement `list_jobs(status_filter)` → returns all jobs, optionally filtered by status | ✅ |
| T-2.1.5 | Write unit tests for all job tools with test DB | ✅ |

---

### Story 2.2 — JD Agent Definition
| Task | Description | Status |
|------|-------------|--------|
| T-2.2.1 | Write `src/hiring_assistant/prompts/jd_prompt.py` — system prompt instructing the agent to draft professional JDs | ✅ |
| T-2.2.2 | Create `src/hiring_assistant/agents/jd_agent.py` — ADK `Agent` with `create_job`, `get_job`, `update_job`, `list_jobs` tools | ✅ |
| T-2.2.3 | Test JD agent standalone: provide a role description, verify JD generation and DB persistence | ✅ |

---

### Story 2.3 — Candidate Tools (AlloyDB CRUD)
| Task | Description | Status |
|------|-------------|--------|
| T-2.3.1 | Implement `add_candidate(name, email, phone, job_id)` → inserts into `candidates` table | ✅ |
| T-2.3.2 | Implement `update_status(candidate_id, new_status)` → updates status field with pipeline validation | ✅ |
| T-2.3.3 | Implement `get_pipeline(job_id?)` → returns all candidates with status, optionally filtered by job | ✅ |
| T-2.3.4 | Implement `get_candidate(candidate_id)` → retrieves single candidate with job title join | ✅ |
| T-2.3.5 | Write unit tests for all candidate tools | ✅ |

---

### Story 2.4 — Candidate Agent Definition
| Task | Description | Status |
|------|-------------|--------|
| T-2.4.1 | Write `src/hiring_assistant/prompts/candidate_prompt.py` — system prompt for candidate management | ✅ |
| T-2.4.2 | Create `src/hiring_assistant/agents/candidate_agent.py` — ADK `Agent` with candidate tools | ✅ |
| T-2.4.3 | Test candidate agent standalone: add candidate, update status, view pipeline | ✅ |

---

## Epic 3 — Schedule Agent via Google Calendar MCP (Phase 3 / Day 3)

> **Goal**: Integrate Google Calendar MCP to enable interview scheduling, rescheduling, and cancellation.

### Story 3.1 — Google Calendar MCP Integration
| Task | Description | Status |
|------|-------------|--------|
| T-3.1.1 | Set up Google Calendar API OAuth 2.0 credentials | ✅ |
| T-3.1.2 | Configure Calendar MCP server connection (SSE transport via `MCPToolset`) | ✅ |
| T-3.1.3 | Verify MCP connectivity — list calendars, create test event | ✅ |

---

### Story 3.2 — Interview Log Tools
| Task | Description | Status |
|------|-------------|--------|
| T-3.2.1 | Implement `create_interview_log(...)` | ✅ |
| T-3.2.2 | Implement `update_interview_status(log_id, status)` — for cancellation/rescheduling | ✅ |
| T-3.2.3 | Implement `get_interviews(candidate_id?)` — retrieve scheduled interviews | ✅ |
| T-3.2.4 | Write unit tests for interview log tools | ✅ |

---

### Story 3.3 — Schedule Agent Definition
| Task | Description | Status |
|------|-------------|--------|
| T-3.3.1 | Write `src/hiring_assistant/prompts/schedule_prompt.py` — system prompt for scheduling context | ✅ |
| T-3.3.2 | Create `src/hiring_assistant/agents/schedule_agent.py` — ADK `Agent` with Calendar MCP tools + interview log tools | ✅ |
| T-3.3.3 | Test schedule agent standalone: create event, reschedule, cancel | ✅ |
| T-3.3.4 | Verify `candidates.interview_scheduled` and `candidates.interview_datetime` are updated when scheduling | ✅ |

---

## Epic 4 — Email Agent via Gmail MCP (Phase 4 / Day 4)

> **Goal**: Integrate Gmail MCP to send personalised candidate emails and log all communications.

### Story 4.1 — Gmail MCP Integration
| Task | Description | Status |
|------|-------------|--------|
| T-4.1.1 | Set up Gmail API OAuth 2.0 credentials | ✅ |
| T-4.1.2 | Configure Gmail MCP server connection (SSE transport via `MCPToolset`) | ✅ |
| T-4.1.3 | Verify MCP connectivity — send test email, draft test email | ✅ |

---

### Story 4.2 — Communication Log Tools
| Task | Description | Status |
|------|-------------|--------|
| T-4.2.1 | Implement `log_communication(candidate_id, type, subject, body)` → inserts into `communications` table | ✅ |
| T-4.2.2 | Implement `get_communications(candidate_id)` → retrieves all comms for a candidate | ✅ |
| T-4.2.3 | Write unit tests for communication tools | ✅ |

---

### Story 4.3 — Email Agent Definition
| Task | Description | Status |
|------|-------------|--------|
| T-4.3.1 | Write `src/hiring_assistant/prompts/email_prompt.py` — system prompt with email templates | ✅ |
| T-4.3.2 | Create `src/hiring_assistant/agents/email_agent.py` — ADK `Agent` with Gmail MCP tools + `log_communication` tool | ✅ |
| T-4.3.3 | Test email agent standalone: draft acknowledgement, send interview invite, send rejection | ✅ |

---

## Phase 2: Building a Custom MCP Server (Hackathon flex)

Building the MCP server from scratch—just like in the Medium article you shared—is significantly more impressive for a hackathon than simply pulling an existing community package!

To satisfy the Hackathon's "Integrate multiple tools via MCP" requirement and show off your engineering chops, we will build a **custom Python MCP server** representing your internal Google Workspace integration.

### Proposed Changes

#### [MODIFY] pyproject.toml
Add necessary dependencies:
- `google-api-python-client`
- `google-auth-httplib2`
- `google-auth-oauthlib`
- `mcp` (Official Anthropic MCP python SDK)

#### [NEW] src/hiring_assistant/mcp_servers/google_workspace_server.py
We will create a standard `stdio` MCP server using the official Python `mcp` library.
This script will:
- Authenticate against Google Workspace.
- Expose the `create_calendar_event` tool via `@app.tool()`
- Expose the `send_email` tool via `@app.tool()`

#### [MODIFY] src/hiring_assistant/agents/schedule_agent.py & email_agent.py
- Update both `MCPToolset` instances to use `StdioConnectionParams`.
- Set the command to `python src/hiring_assistant/mcp_servers/google_workspace_server.py`.
- Both agents will communicate natively over the MCP protocol to your custom background process!

> [!WARNING]
> **Authentication Requirement:**
> After I build this custom python MCP server, you will need to provide valid Google Workspace credentials for it to use. For a Hackathon, you will create an OAuth Desktop Client ID in Google Cloud Console, save it as `credentials.json` in your repo, and run a quick script to generate a `token.json` file. 

## User Action Required
Please approve this plan! We are going to build the custom MCP server natively in Python.

## Epic 5 — Primary Agent Orchestration & Testing (Phase 5 / Day 5)

> **Goal**: Wire up the primary agent to coordinate all 4 sub-agents and handle multi-step workflows end-to-end.

### Story 5.1 — Primary Agent Definition
| Task | Description | Status |
|------|-------------|--------|
| T-5.1.1 | Write `src/hiring_assistant/prompts/primary_prompt.py` — master system prompt covering intent detection, sub-agent delegation, and response synthesis | ✅ |
| T-5.1.2 | Create `src/hiring_assistant/agents/primary_agent.py` — root ADK `Agent` with all 4 sub-agents registered | ✅ |
| T-5.1.3 | Configure agent transfer/delegation strategy (auto vs manual routing) | ✅ |

---

### Story 5.2 — API Integration
| Task | Description | Status |
|------|-------------|--------|
| T-5.2.1 | Wire `/run` POST endpoint to invoke `primary_agent` with user message, return agent response | ✅ |
| T-5.2.2 | Wire `/pipeline` GET endpoint to query `candidates` + `jobs` join | ✅ |
| T-5.2.3 | Wire `/jobs` GET endpoint to query `jobs` table | ✅ |
| T-5.2.4 | Wire `/candidate/{id}` GET endpoint to query single candidate | ✅ |
| T-5.2.5 | Add stateful session management via ADK `InMemoryRunner` with `session_id` pass-through for multi-turn conversations | ✅ |

---

### Story 5.3 — End-to-End Workflow Testing
| Task | Description | Status |
|------|-------------|--------|
| T-5.3.1 | Test Workflow 1: "Create a JD for Senior Python Engineer" → JD stored in DB | ✅ |
| T-5.3.2 | Test Workflow 2: "Add candidate Priya Sharma for Senior Python Engineer" → candidate in DB + email sent | ✅ |
| T-5.3.3 | Test Workflow 3: "Schedule interview with Priya on April 10th at 3pm" → calendar event + email + status update | ✅ |
| T-5.3.4 | Test Workflow 4: "Show me the current hiring pipeline" → structured table returned | ✅ |
| T-5.3.5 | Test edge cases: unknown intent, missing data, duplicate candidates, invalid job_id | ✅ |

---

## Epic 6 — Cloud Run Deployment (Phase 6 / Day 6)

> **Goal**: Containerize the application and deploy to Cloud Run with AlloyDB connectivity.

### Story 6.1 — Containerization
| Task | Description | Status |
|------|-------------|--------|
| T-6.1.1 | Create `Dockerfile` — multi-stage build, Python 3.13, uvicorn production config | ✅ |
| T-6.1.2 | Test Docker build and local container run | ✅ |

---

### Story 6.2 — GCP Infrastructure Setup
| Task | Description | Status |
|------|-------------|--------|
| T-6.2.1 | Provision AlloyDB cluster and primary instance (use codelab one-click setup) | ☐ |
| T-6.2.2 | Enable Public IP on AlloyDB instance + whitelist dev machine IP | ☐ |
| T-6.2.3 | Run schema migration (`001_initial_schema.sql`) against AlloyDB | ☐ |
| T-6.2.4 | Store secrets in Google Secret Manager (DB creds, API keys) | ☐ |
| T-6.2.5 | Set up IAM: AlloyDB Client role for Cloud Run service account, Vertex AI User for AlloyDB service agent | ☐ |

---

### Story 6.3 — Cloud Run Deployment
| Task | Description | Status |
|------|-------------|--------|
| T-6.3.1 | Deploy via `gcloud beta run deploy` with `--source .`, `--vpc-egress=all-traffic`, and env vars | ☐ |
| T-6.3.2 | Switch `DATABASE_URL` to Private IP for production | ☐ |
| T-6.3.3 | Remove Public IP / `0.0.0.0/0` from AlloyDB authorized networks | ☐ |
| T-6.3.4 | Verify all 4 API endpoints work against AlloyDB in production | ☐ |
| T-6.3.5 | Set up Cloud Logging for monitoring | ☐ |

---

## Epic 7 — Documentation & Submission (Phase 7 / Day 7)

> **Goal**: Final documentation, demo preparation, and hackathon submission.

### Story 7.1 — Documentation
| Task | Description | Status |
|------|-------------|--------|
| T-7.1.1 | Write comprehensive `README.md` — overview, architecture diagram, setup guide, API docs | ☐ |
| T-7.1.2 | Add inline code documentation and docstrings | ☐ |
| T-7.1.3 | Create `ARCHITECTURE.md` with detailed system design | ☐ |

---

### Story 7.2 — Demo & Submission
| Task | Description | Status |
|------|-------------|--------|
| T-7.2.1 | Prepare demo script covering all 4 sample workflows | ☐ |
| T-7.2.2 | Record demo video/GIF showing end-to-end flow | ☐ |
| T-7.2.3 | Verify all 5 hackathon requirements are demonstrably met | ☐ |
| T-7.2.4 | Final code cleanup and submission | ☐ |

---

## Dependency Graph

```mermaid
graph TD
    E1["Epic 1: Foundation ✅"] --> E2["Epic 2: JD + Candidate Agents"]
    E1 --> E3["Epic 3: Schedule Agent"]
    E1 --> E4["Epic 4: Email Agent"]
    E2 --> E5["Epic 5: Primary Agent + Integration"]
    E3 --> E5
    E4 --> E5
    E5 --> E6["Epic 6: Cloud Run Deployment"]
    E6 --> E7["Epic 7: Docs & Submission"]
```

> [!TIP]
> Epics 2, 3, and 4 can be developed **in parallel** after Epic 1 is complete, since each sub-agent is independent. Epic 5 requires all sub-agents to be ready.

---

## Task Summary

| Epic | Stories | Tasks | Phase | Status |
|------|---------|-------|-------|--------|
| Epic 1 — Foundation & Infrastructure | 3 | 14 | Day 1 | ✅ (12/14 done) |
| Epic 2 — JD Agent & Candidate Agent | 4 | 13 | Day 2 | ☐ |
| Epic 3 — Schedule Agent (Calendar MCP) | 3 | 11 | Day 3 | ☐ |
| Epic 4 — Email Agent (Gmail MCP) | 3 | 8 | Day 4 | ☐ |
| Epic 5 — Primary Agent Orchestration | 3 | 10 | Day 5 | ☐ |
| Epic 6 — Cloud Run Deployment | 3 | 10 | Day 6 | ☐ |
| Epic 7 — Documentation & Submission | 2 | 7 | Day 7 | ☐ |
| **Total** | **21** | **73** | **7 Days** | |

---

## Verification Plan

### Automated Tests
- Unit tests for all tool functions against AlloyDB (test schema)
- Integration tests for each agent independently
- End-to-end API tests for all 4 `/run` workflows
- `pytest` with `pytest-asyncio` for async DB operations

### Manual Verification
- Test all 4 sample workflows from the PRD via API calls
- Verify Calendar events appear in Google Calendar
- Verify emails are received by test candidates
- Verify AlloyDB data consistency after multi-step workflows
- Load test Cloud Run deployment for <10s response time
