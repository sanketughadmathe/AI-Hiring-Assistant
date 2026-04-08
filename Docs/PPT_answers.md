# AI Hiring Assistant — PPT Answers

---

## 1. Brief About the Idea

**AI Hiring Assistant** is a full-stack, multi-agent AI recruitment platform that automates the entire hiring lifecycle — from writing inclusive job descriptions to screening resumes, scheduling interviews, and communicating with candidates — through a single conversational interface backed by a production-grade web dashboard.

Built on **Google ADK** and powered by **Gemini 2.5 Flash**, the system orchestrates **six specialized agents** (1 orchestrator + 5 domain agents) that collectively handle:

- **AI-powered JD generation** with automatic **bias detection** across 5 categories (gender, age, cultural, disability, exclusionary)
- **Intelligent candidate screening** using a hybrid of **Gemini signal extraction + pgvector semantic search** in AlloyDB, producing transparent, explainable scores
- **PDF resume upload and parsing** with server-side text extraction, chunking, embedding (768-dim), and vector storage for similarity search
- **Interview scheduling** with **Google Calendar + Google Meet** integration, including interviewer **conflict detection**
- **Automated email workflows** via Gmail — templated status notifications and AI-drafted personalized messages
- **Real-time analytics dashboard** with pipeline funnels, screening distributions, skill gap analysis, and recruiter hours-saved metrics

Instead of juggling spreadsheets, calendar apps, email clients, and ATS platforms, a recruiter simply *talks* to the assistant or uses the web UI — and the system handles everything end-to-end, with all data persisted in **Google AlloyDB** as the single source of truth.

---

## 2. Your Solution Should Be Able to Explain the Following

### 2.1 How did you approach the common problem statement and translate it into a working solution using ADK, MCP/AlloyDB AI while ensuring Hackathon's core requirements are met?

We identified that recruitment is fundamentally a **multi-step coordination problem** — it involves creating jobs, tracking candidates, scheduling interviews, and communicating — all across disconnected tools. This naturally maps to a **multi-agent architecture** where each domain gets a specialized agent.

**Translation to ADK + MCP + AlloyDB:**

| Hackathon Requirement | Our Implementation |
|---|---|
| **Primary agent coordinating sub-agents** | `primary_agent` (ADK `Agent`) acts as the orchestrator — it understands user intent via Gemini 2.5 Flash and delegates to 5 sub-agents: `jd_agent`, `candidate_agent`, `screening_agent`, `schedule_agent`, `email_agent` |
| **Store & retrieve structured data from a database** | AlloyDB (PostgreSQL-compatible) stores 6 tables: `jobs`, `candidates`, `communications`, `interview_logs`, `candidate_screenings`, `resume_chunks`. All agents read/write via async parameterized SQL (asyncpg) |
| **Integrate multiple tools via MCP** | Google Calendar MCP (create events with Google Meet) + Gmail MCP (send emails) — both exposed via a FastMCP server connected to ADK via stdio transport |
| **Handle multi-step workflows** | e.g., "Schedule an interview" → `schedule_agent` checks DB for conflicts → creates Calendar event with Meet → logs in `interview_logs` → emails candidate with links → updates status to "Interview" |
| **Deploy as API-based system** | FastAPI on Google Cloud Run, with REST endpoints for chat (`/run`), pipeline view (`/pipeline`), job management (`/jobs`), and a full web UI served from the same service |

**AlloyDB AI specifically** powers our intelligent screening pipeline: resumes are chunked, embedded (Gemini embeddings), and stored as vectors using the **pgvector** extension in AlloyDB. When screening, we perform cosine-similarity retrieval of the most relevant resume excerpts against the job description, then feed those to Gemini for structured signal extraction — combining vector search with LLM reasoning.

---

### 2.2 What real-world problem does your solution address, and what practical impact does it create for users?

**The Problem:**

Recruitment in small to mid-sized organizations is a **fragmented, time-intensive, and bias-prone process**. Recruiters manually draft job descriptions (often with unintentional bias), spend 15–30 minutes screening each resume with no consistent framework, coordinate interviews through 5–10 email exchanges, and track candidates across disconnected spreadsheets, calendars, and inboxes — resulting in slow hiring cycles, poor candidate experience, recruiter burnout, and zero data-driven insights.

Six compounding pain points make this worse:

| # | Pain Point | Current Reality |
|---|---|---|
| 1 | **Biased job descriptions** | JDs are written with unintentional gender, age, or cultural bias — discouraging diverse applicants before they even apply |
| 2 | **Resume overload** | No consistent scoring framework; each resume takes 15–30 minutes to manually evaluate |
| 3 | **Black-box screening** | Existing AI tools produce opaque "fit scores" with no explanation — making it impossible to justify decisions to hiring managers |
| 4 | **Fragmented tools** | Candidate data in spreadsheets, emails in Gmail, interviews in Calendar, notes in Slack — no single source of truth |
| 5 | **Scheduling friction** | Interview scheduling involves multiple email exchanges, manual Google Meet link creation, and no conflict detection |
| 6 | **Delayed communication** | Candidates wait hours to days for acknowledgements, status updates, or rejections — damaging employer brand |

Existing solutions either cost **\$5,000–$50,000/year** (Greenhouse, Lever) with rigid workflows, or rely on generic AI chatbots that lack database persistence, tool integration, and explainability.

**How AI Hiring Assistant Solves Each Pain Point:**

| Pain Point | Our Solution | Measurable Impact |
|---|---|---|
| **Biased JDs** | Gemini analyzes every JD for bias across 5 categories (gender, age, cultural, disability, exclusionary), flags problematic phrases, and suggests inclusive alternatives | Bias score 0–100 with actionable rewrites before publishing |
| **Resume overload** | Automated background screening on candidate add — resumes are chunked, embedded as 768-dim vectors in AlloyDB (pgvector), semantically matched against the JD, and scored by Gemini | **< 10 seconds** per candidate vs. 15–30 min manual |
| **Black-box screening** | Transparent 4-factor scoring (skill match 40%, experience 25%, project relevance 15%, semantic similarity 20%) with strengths, missing skills, risk flags, and reasoning for every candidate | Fully explainable AI — recruiters can justify every decision |
| **Fragmented tools** | AlloyDB as single source of truth: 6 tables covering jobs, candidates, screenings, communications, interviews, and resume vectors — all accessible via web dashboard and chat | One database, one dashboard, one interface |
| **Scheduling friction** | Single chat command → DB conflict check → Google Calendar event with Google Meet link → candidate email with join details | **Zero manual calendar work** — one command does it all |
| **Delayed communication** | Auto-emails on every status change (Applied, Screening, Interview, Offer, Rejected) + AI-drafted personalized messages via Gmail API | **< 5 min** from application to acknowledgement email |

**Additional capabilities beyond the original scope:**

| Feature | Practical Impact |
|---|---|
| **PDF Resume Upload** | Recruiters upload PDFs in the web UI; server extracts text, chunks and embeds vectors, and triggers re-screening automatically |
| **Analytics Dashboard** | Pipeline funnel, screening distribution charts, skill gap analysis, hours-saved estimates — enabling data-driven hiring decisions |
| **Interviewer Conflict Detection** | Database check prevents double-booking interviewers before Calendar events are created |
| **Semantic Resume Search** | Cosine-similarity match all stored resumes against a new JD — instant shortlisting across the entire talent pool |
| **JD AI Polish** | One-click AI refinement of job descriptions for clarity, tone, and completeness |

**Target users:** Small to mid-sized startups and tech teams (5–200 employees) without dedicated ATS tooling — replacing expensive ATS subscriptions with a pay-per-use Google Cloud solution.

---
### NEW 2.2 What real-world problem does your solution address, and what practical impact does it create for users?

**The Problem:**

Recruitment at small and mid-sized companies is **fragmented, slow, and bias-prone**. Recruiters manually draft job descriptions, spend 15–30 minutes screening each resume, coordinate interviews across 5–10 email exchanges, and track candidates across spreadsheets, inboxes, and calendars — leading to slow hiring cycles, poor candidate experience, and zero data-driven insight.

Six pain points make it worse:

| # | Pain Point | Current Reality |
|---|---|---|
| 1 | **Biased JDs** | Unintentional gender, age, or cultural bias discourages diverse applicants before they even apply |
| 2 | **Resume overload** | No consistent framework; manual screening takes 15–30 min per candidate |
| 3 | **Black-box AI** | Opaque "fit scores" with no reasoning — impossible to justify to hiring managers |
| 4 | **Fragmented tools** | Data split across spreadsheets, Gmail, Calendar, and Slack — no single source of truth |
| 5 | **Scheduling friction** | Multiple email exchanges + manual Meet link creation just to book one interview |
| 6 | **Slow communication** | Candidates wait hours or days for updates — damaging employer brand |

Existing tools cost **\$5,000–$50,000/year** (Greenhouse, Lever) with rigid workflows, or are generic AI chatbots with no persistence, integrations, or explainability.

---

**How AI Hiring Assistant Solves Each Pain Point:**

| Pain Point | Our Solution | Impact |
|---|---|---|
| **Biased JDs** | Gemini scans every JD across 5 bias categories, flags phrases, and rewrites them | Bias score 0–100 with actionable fixes before publishing |
| **Resume overload** | Resumes are chunked, embedded as 768-dim vectors in AlloyDB, and semantically matched + scored by Gemini automatically | **< 10 seconds** per candidate vs. 15–30 min manual |
| **Black-box AI** | 4-factor transparent scoring — skill match (40%), experience (25%), project relevance (15%), semantic similarity (20%) — with strengths, gaps, and reasoning per candidate | Fully explainable; every decision is justifiable |
| **Fragmented tools** | AlloyDB as single source of truth across 6 tables — jobs, candidates, screenings, communications, interviews, vectors | One database. One dashboard. One interface. |
| **Scheduling friction** | One chat command → conflict check → Calendar event + Meet link → candidate email | Zero manual calendar work |
| **Slow communication** | Auto-emails on every status change + AI-drafted personalized messages via Gmail API | **< 5 min** from application to acknowledgement |

---

**Additional Capabilities:**

| Feature | Impact |
|---|---|
| **PDF Resume Upload** | Upload in the UI → auto-extract, embed, and re-screen instantly |
| **Analytics Dashboard** | Pipeline funnel, skill gap analysis, hours-saved estimates — data-driven hiring |
| **Conflict Detection** | DB check prevents double-booking before any Calendar event is created |
| **Semantic Resume Search** | Match all stored resumes against a new JD — instant cross-pool shortlisting |
| **JD AI Polish** | One-click refinement for clarity, tone, and completeness |

**Target users:** Startups and tech teams of 5–200 employees replacing expensive ATS subscriptions with a pay-per-use Google Cloud solution.


### 2.3 What is the core approach or workflow behind your solution?

The core approach is an **Orchestrator-Delegate Multi-Agent Architecture** with three key principles:

1. **Natural Language as the Interface**: The recruiter speaks naturally; the primary agent understands intent and routes to the right sub-agent
2. **Specialized Agents for Domain Tasks**: Each sub-agent has focused tools and prompts for its domain
3. **AlloyDB as the Single Source of Truth**: All state is persisted in a relational database with vector capabilities

**Core Workflow (Candidate Lifecycle):**

```
Recruiter: "Create a JD for Senior Python Engineer"
    → primary_agent → jd_agent → Gemini drafts JD → bias analysis → AlloyDB INSERT

Recruiter: "Add candidate Priya Sharma for that role"
    → primary_agent → candidate_agent → AlloyDB INSERT → background: chunk resume →
      embed vectors → pgvector store → Gemini screening → score & rank → auto-update pipeline

Recruiter: "Schedule interview with Priya on April 10th 3pm"
    → primary_agent → schedule_agent → check DB for conflicts →
      Google Calendar event (with Meet link) → interview_logs INSERT →
      email candidate with details → status → "Interview"

Recruiter: "Show me the pipeline"
    → primary_agent → candidate_agent → AlloyDB JOIN query → formatted response
```

---

## 3. Opportunities

### 3.1 How different is it from existing ideas?

| Feature | Traditional ATS (Greenhouse, Lever) | ChatGPT/Generic AI | **AI Hiring Assistant** |
|---|---|---|---|
| Multi-agent orchestration | ❌ Monolithic | ❌ Single agent | ✅ 6 specialized agents via ADK |
| Built-in calendar + email | ❌ Requires integration | ❌ No access | ✅ Native Google Calendar + Gmail MCP |
| AI resume screening with explainability | ⚠️ Black box scoring | ❌ No database | ✅ Transparent scores with reasoning, strengths, gaps |
| JD bias detection | ❌ Manual or addon | ⚠️ Ad-hoc prompting | ✅ Automatic bias scoring (gender, age, cultural, disability) |
| Vector semantic search | ❌ Keyword only | ❌ No persistence | ✅ pgvector embeddings in AlloyDB |
| Conversational interface | ❌ Form-based | ✅ Chat | ✅ Chat + Web UI + REST API |
| Cost | $$$$ (per seat/month) | $20/month + manual work | ✅ Pay-per-use (Cloud Run + AlloyDB) |
| Google ecosystem native | ❌ Third-party | ❌ OpenAI-based | ✅ Gemini + ADK + AlloyDB + Cloud Run |

### 3.2 USP of the Proposed Solution

> **"The only AI hiring system that combines multi-agent orchestration (Google ADK), intelligent resume screening (Gemini + pgvector), automatic JD bias detection, and native Google Workspace integration — all in a single conversational interface, deployed on fully-managed Google Cloud infrastructure."**

Key differentiators:
1. **Explainable AI Screening**: Not a black box — shows skill match %, experience match %, project relevance, semantic similarity, strengths, missing skills, and risk flags for every candidate
2. **JD Bias Guardian**: Automatic bias scoring (0-100) with flagged phrases, categories, and suggested rewrites before publishing
3. **Zero-config Google Workspace**: Calendar events with Google Meet + automated candidate emails — no Zapier/Make needed
4. **AlloyDB + pgvector**: Enterprise-grade relational storage with vector search in one database (no separate vector DB)
5. **Background Auto-Screening**: When a candidate is added, screening runs automatically in the background — recruiter sees results when they check the pipeline

---

## 4. List of Features Offered by the Solution

### Core Features
1. **🤖 Conversational AI Interface** — Natural language interaction with the hiring assistant
2. **📝 AI Job Description Generation** — Gemini-powered JD drafting from role title + requirements
3. **🔍 JD Bias Detection & Analysis** — Automatic scoring for gender, age, cultural, disability, and exclusionary bias with fix suggestions
4. **👤 Candidate Pipeline Management** — Full lifecycle tracking (Applied → Screening → Interview → Offer → Hired/Rejected)
5. **📊 AI Resume Screening** — Multi-factor scoring (skill match, experience, project relevance, semantic similarity) with explainable reasoning
6. **🔎 Semantic Resume Search** — pgvector-powered cosine similarity search across all candidate resumes against job requirements
7. **📅 Interview Scheduling** — Google Calendar event creation with automatic Google Meet link generation
8. **⚡ Interviewer Conflict Detection** — Database check for overlapping interview slots before scheduling
9. **📧 Automated Email Communication** — Templated emails for status changes (acknowledgement, screening, interview invite, offer, rejection)
10. **📨 Custom Email Drafting** — AI-composed personalized emails via Gmail
11. **📈 Analytics Dashboard** — Pipeline funnel, skill gap analysis, screening distribution, hours-saved metrics

### Technical Features
12. **🔄 Background Auto-Screening** — Candidates screened automatically upon application
13. **📄 PDF Resume Upload & Extraction** — Server-side PDF text extraction with automatic vector reindexing
14. **🏗️ Multi-Agent Orchestration** — 6 ADK agents with clean delegation patterns
15. **🌐 REST API** — 20 endpoints for programmatic access
16. **💻 Web UI** — Full-featured SPA served from the same backend
17. **☁️ Cloud-Native Deployment** — Dockerized for Google Cloud Run with AlloyDB

---

## 5. Process Flow Diagram

### End-to-End Recruitment Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                    RECRUITER INTERACTS (Chat / Web UI)              │
└───────────────┬───────────────┬───────────────┬─────────────────────┘
                │               │               │
        ┌───────▼──────┐ ┌─────▼──────┐ ┌──────▼────────┐
        │  Create Job  │ │Add Candidate│ │Schedule Interv│
        └───────┬──────┘ └─────┬──────┘ └──────┬────────┘
                │               │               │
        ┌───────▼──────┐ ┌─────▼──────┐ ┌──────▼────────┐
        │  JD Agent    │ │ Candidate  │ │ Schedule Agent │
        │  (Gemini)    │ │   Agent    │ │               │
        └───────┬──────┘ └─────┬──────┘ └──────┬────────┘
                │               │               │
        ┌───────▼──────┐ ┌─────▼──────┐ ┌──────▼────────┐
        │ Bias Analysis│ │Background  │ │ Check DB for  │
        │ (Gemini)     │ │Auto-Screen │ │  conflicts    │
        └───────┬──────┘ └─────┬──────┘ └──────┬────────┘
                │               │               │
        ┌───────▼──────┐ ┌─────▼──────┐ ┌──────▼────────┐
        │Save to AlloyDB│ │Chunk→Embed │ │Create Calendar│
        │ (jobs table) │ │→pgvector   │ │Event + Meet   │
        └───────┬──────┘ └─────┬──────┘ └──────┬────────┘
                │              │              │
                │        ┌─────▼──────┐ ┌──────▼────────┐
                │        │Gemini Score│ │Log interview  │
                │        │& Rank      │ │in AlloyDB     │
                │        └─────┬──────┘ └──────┬────────┘
                │              │               │
                │        ┌─────▼──────┐ ┌──────▼────────┐
                │        │Auto-update │ │Email candidate│
                │        │pipeline    │ │(Gmail API)    │
                │        └─────┬──────┘ └──────┬────────┘
                │               │               │
        ┌───────▼───────────────▼───────────────▼────────┐
        │           Send Status Email (Gmail API)        │
        └───────────────────┬────────────────────────────┘
                            │
        ┌───────────────────▼────────────────────────────┐
        │     Log Communication → AlloyDB                │
        └────────────────────────────────────────────────┘
```

### Candidate Screening Pipeline Detail

```
Resume Text Input
       │
       ▼
┌──────────────────┐
│ Chunk Text       │  max_chars=1200, overlap=200
│ (Non-overlapping │
│  sections)       │
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Gemini Embeddings│  model: gemini-embedding-001
│ (768 dimensions) │  batch size: 16
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Store in pgvector│  resume_chunks table
│ (AlloyDB)        │  HNSW index for fast search
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Query: Embed JD  │  Cosine similarity
│ → Top-K chunks   │  top_k = 8
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Gemini Signal    │  Structured JSON output
│ Extraction       │  ScreeningSignals schema
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ Deterministic Weighted Score             │
│                                          │
│ score = 100 × (0.40 × skill_match       │
│              + 0.25 × experience_match   │
│              + 0.15 × project_match      │
│              + 0.20 × semantic_match)    │
│                                          │
│ ≥75 → SHORTLIST  │  50-74 → MAYBE       │
│ <50 → REJECT     │                      │
└──────────────────────────────────────────┘
```

---

## 6. Wireframes/Mock Diagrams

The following wireframes illustrate the planned UI layout and user interactions for each key screen of the AI Hiring Assistant. All wireframes are saved in `Docs/wireframes/`.

### 6.1 Chat Interface
![Chat Interface Wireframe](wireframes/01_chat_interface.png)
- Conversational panel with recruiter ↔ AI assistant message bubbles
- Left sidebar navigation: Chat, Pipeline, Jobs, Analytics
- Message input field with send button at bottom
- AI responses include formatted JD content with action buttons (Copy, Regenerate, Post Job)

### 6.2 Pipeline View (Kanban Board)
![Pipeline View Wireframe](wireframes/02_pipeline_view.png)
- Kanban-style columns: Applied → Screening → Interview → Offer → Hired → Rejected
- Candidate cards showing: name, role, AI screening score (e.g., "Score: 85/100"), status
- Job filter dropdown at top, "Add Candidate" button
- Each card is clickable to open candidate detail

### 6.3 Job Builder with Bias Detection
![Job Builder Wireframe](wireframes/03_job_builder_bias.png)
- Left panel: Job creation form (Title, Description, Requirements with dynamic add/remove)
- Right panel: **Bias Analysis Panel** — bias score gauge (0-100), flagged phrases with suggested rewrites, category tags (gender, age, cultural, disability)
- Action buttons: Save and AI Polish

### 6.4 Candidate Detail with AI Screening
![Candidate Detail Wireframe](wireframes/04_candidate_screening.png)
- Header: Candidate name, email, phone, applied role, status badge
- Left column: Resume text display with "Upload PDF" button
- Right column: **AI Screening Results** — overall score with SHORTLIST/MAYBE/REJECT badge, four progress bars (Skill Match, Experience, Project Relevance, Semantic Match), Strengths, Missing Skills, and Risk Flags sections

### 6.5 Analytics Dashboard
![Analytics Dashboard Wireframe](wireframes/05_analytics_dashboard.png)
- Top metric cards: Total Jobs, Total Candidates, Interviews Scheduled, Hours Saved
- Middle: Pipeline funnel chart (Applied → Hired) + Screening distribution donut chart (SHORTLIST / MAYBE / REJECT)
- Bottom: Top Skill Gaps bar chart + Recent Activity feed

---

## 7. Architecture Diagram of the Proposed Solution

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          CLIENT LAYER                                   │
│   ┌─────────────────────┐         ┌──────────────────────┐             │
│   │  Web UI (SPA)       │         │  REST API Clients    │             │
│   │  HTML + CSS + JS    │         │  (Postman, cURL)     │             │
│   └─────────┬───────────┘         └──────────┬───────────┘             │
└─────────────┼────────────────────────────────┼─────────────────────────┘
              │                                │
              ▼                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    APPLICATION LAYER (Google Cloud Run)                  │
│                                                                         │
│   ┌─────────────────────────────────────────────┐                      │
│   │  FastAPI Server (Uvicorn)                    │                      │
│   │  • REST API (20 endpoints)                   │                      │
│   │  • Static file serving (frontend)            │                      │
│   │  • CORS + Cache-Control middleware           │                      │
│   └──────────────────────┬──────────────────────┘                      │
│                          │                                              │
│   ┌──────────────────────▼──────────────────────┐                      │
│   │         ADK Multi-Agent System               │                      │
│   │                                              │                      │
│   │   ┌──────────────────────────────────┐      │                      │
│   │   │     PRIMARY AGENT (Orchestrator) │      │                      │
│   │   │        Gemini 2.5 Flash          │      │                      │
│   │   └──┬─────┬──────┬──────┬──────┬────┘      │                      │
│   │      │     │      │      │      │            │                      │
│   │   ┌──▼──┐┌─▼───┐┌─▼────┐┌▼────┐┌▼─────┐    │                      │
│   │   │ JD  ││Cand ││Screen││Sched││Email │    │                      │
│   │   │Agent││Agent││Agent ││Agent││Agent │    │                      │
│   │   └──┬──┘└──┬──┘└──┬───┘└──┬──┘└──┬───┘    │                      │
│   │      │      │      │       │      │         │                      │
│   └──────┼──────┼──────┼───────┼──────┼─────────┘                      │
│          │      │      │       │      │                                 │
│   ┌──────▼──────▼──────▼───────┼──────┼─────────┐                      │
│   │     Service Layer           │      │         │                      │
│   │  • Screening (Gemini+pgvec)│      │         │                      │
│   │  • Embeddings (768-dim)    │      │         │                      │
│   │  • Bias Analysis           │      │         │                      │
│   │  • JD Polish               │      │         │                      │
│   │  • Analytics               │      │         │                      │
│   │  • PDF Extraction          │      │         │                      │
│   └────────────────────────────┘      │         │                      │
│                                ┌──────▼─────────▼──┐                   │
│                                │  MCP Server        │                   │
│                                │  (FastMCP - stdio) │                   │
│                                └──────┬─────────┬──┘                   │
└───────────────────────────────────────┼─────────┼──────────────────────┘
                                        │         │
┌───────────────────────────────────────┼─────────┼──────────────────────┐
│                    GOOGLE CLOUD SERVICES                                │
│                                       │         │                      │
│   ┌────────────────┐  ┌──────────────▼──┐  ┌──▼──────────┐           │
│   │ Vertex AI      │  │Google Calendar  │  │ Gmail API   │           │
│   │ (Gemini 2.5    │  │API              │  │             │           │
│   │  Flash +       │  │(+ Google Meet)  │  │             │           │
│   │  Embeddings)   │  └─────────────────┘  └─────────────┘           │
│   └────────────────┘                                                   │
└────────────────────────────────────────────────────────────────────────┘
                                        │
┌───────────────────────────────────────▼────────────────────────────────┐
│                         DATA LAYER                                     │
│                                                                        │
│   ┌────────────────────────────────────────────────────────────┐       │
│   │              Google AlloyDB (PostgreSQL + pgvector)         │       │
│   │                                                            │       │
│   │  ┌──────────┐ ┌───────────┐ ┌────────────────┐           │       │
│   │  │  jobs    │ │candidates │ │communications  │           │       │
│   │  └──────────┘ └───────────┘ └────────────────┘           │       │
│   │  ┌──────────────┐ ┌────────────────────┐ ┌────────────┐  │       │
│   │  │interview_logs│ │candidate_screenings│ │resume_chunks│  │       │
│   │  └──────────────┘ └────────────────────┘ │(pgvector)  │  │       │
│   │                                          └────────────┘  │       │
│   └────────────────────────────────────────────────────────────┘       │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 8. Technologies/Google Services Used (+ Rationale)

### Why This Specific AI Stack?

| Technology | Role | Why We Chose It |
|---|---|---|
| **Google ADK** | Multi-agent orchestration | Purpose-built for multi-agent systems; native support for tool registration, sub-agent delegation, and MCP integration. Much cleaner than manually chaining LangChain agents |
| **Gemini 2.5 Flash** | LLM for reasoning, screening, bias analysis | Best latency-to-quality ratio for structured output tasks; native JSON mode for reliable signal extraction; part of Google ecosystem (ADC auth on Cloud Run) |
| **Google AlloyDB** | Primary database | PostgreSQL-compatible (full SQL + joins) with **pgvector** for vector search — one database for both relational data AND embeddings. Enterprise-grade with 99.99% SLA. Stronger technical signal than Firestore for a hackathon |
| **pgvector (in AlloyDB)** | Resume vector storage + similarity search | Eliminates the need for a separate vector database (Pinecone, Weaviate). Cosine similarity search with HNSW indexing, directly alongside relational data |
| **Vertex AI** | Gemini hosting + embeddings | Production-grade managed inference; Application Default Credentials (ADC) on Cloud Run means no API keys to manage |
| **Google Cloud Run** | Deployment | Serverless containerized deployment; scales to zero (cost-effective); scales up automatically; native AlloyDB Private IP connectivity |
| **Google Calendar API (via MCP)** | Interview scheduling | Direct integration with Google Workspace; creates events with Google Meet video links automatically |
| **Gmail API (via MCP)** | Candidate communication | Sends emails from the recruiter's actual Gmail account (not a generic noreply) — better candidate experience |
| **FastAPI** | REST API framework | Async-native (critical for asyncpg + ADK); automatic OpenAPI docs; Pydantic validation built-in |
| **asyncpg** | Database driver | Fastest PostgreSQL driver for Python; native async support; connection pooling |
| **MCP (Model Context Protocol)** | Tool integration standard | Google-endorsed standard for connecting AI agents to external tools; clean abstraction over Calendar + Gmail APIs |

### How It Supports Scalability & Real-World Deployment

```
Scalability:
├── Cloud Run auto-scaling (0 → N containers based on traffic)
├── AlloyDB read replicas for query scaling
├── Stateless API design (any container can serve any request)
├── Background task processing (screening doesn't block the API response)
└── Connection pooling (asyncpg pool: 2-10 connections per container)

Production Readiness:
├── Multi-stage Docker build (minimal runtime image)
├── Vertex AI ADC auth (no API keys in production)
├── Pydantic input validation on all endpoints
├── Parameterized SQL queries (SQL injection prevention)
├── Graceful migration handling (works across partial schema states)
├── Health check endpoint for container orchestration
└── Cloud Logging integration via stdout
```

---

## 9. Snapshots of the Prototype

> **Note for PPT:** Take screenshots of the following flows from the running application:

1. **Chat conversation** — Show a multi-turn flow (e.g., "Create a JD" → bias result → "Add candidate" → screening result)
2. **Pipeline view** — Show candidates across different stages with screening scores
3. **Job Builder** — Show the JD creation form with bias analysis panel
4. **Candidate detail** — Show a screened candidate with the explainability panel (scores, strengths, gaps)
5. **Analytics dashboard** — Show the dashboard with pipeline funnel and metrics
6. **Interview scheduling** — Show the chat flow of scheduling with Google Meet link
7. **Mobile responsive view** — Show the UI on a mobile viewport

> **Tip:** Run the app locally (`uvicorn hiring_assistant.main:app --host 0.0.0.0 --port 8080`) or use the Cloud Run deployment to capture these screenshots.
