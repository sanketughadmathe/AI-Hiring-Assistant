# Product Requirements Document
## AI Hiring Assistant
**Version:** 1.1
**Date:** April 2026
**Author:** Sanket Ughadmathe

---

## 1. Executive Summary

AI Hiring Assistant is a multi-agent AI system built on Google ADK and Gemini 2.5 Flash that automates end-to-end recruitment workflows. It coordinates specialised sub-agents to handle job description drafting, candidate tracking, interview scheduling, and email communication — all through a single conversational interface deployed on Google Cloud Run, with structured data persisted in Google AlloyDB.

---

## 2. Problem Statement

Recruitment in small to mid-sized organizations is a **fragmented, time-intensive, and bias-prone process**. Recruiters manually draft job descriptions (often with unintentional bias), spend 15–30 minutes screening each resume with no consistent framework, coordinate interviews through 5–10 email exchanges, and track candidates across disconnected spreadsheets, calendars, and inboxes — resulting in slow hiring cycles, poor candidate experience, recruiter burnout, and zero data-driven insights.

This leads to:
- **Biased job descriptions** — JDs are written with unintentional gender, age, or cultural bias, discouraging diverse applicants before they even apply
- **Resume overload** — No consistent scoring framework; each resume takes 15–30 minutes to manually evaluate
- **Black-box screening** — Existing AI tools produce opaque "fit scores" with no explanation, making it impossible to justify decisions to hiring managers
- **Fragmented tools** — Candidate data in spreadsheets, emails in Gmail, interviews in Calendar, notes in Slack — no single source of truth
- **Scheduling friction** — Interview scheduling involves multiple email exchanges, manual Google Meet link creation, and no conflict detection
- **Delayed communication** — Candidates wait hours to days for acknowledgements, status updates, or rejections — damaging employer brand

Existing solutions either cost **$5,000–$50,000/year** (Greenhouse, Lever) with rigid workflows, or rely on generic AI chatbots that lack database persistence, tool integration, and explainability. There is no affordable, conversational, end-to-end hiring platform that combines AI-powered screening with transparent scoring, bias-free JD creation, and native Google Workspace integration — all from a single interface.

**Target users:** Small to mid-sized startups and tech teams (5–200 employees) without dedicated ATS tooling.

---

## 3. Goals and Objectives

| Goal | Metric |
|------|--------|
| Reduce time spent on recruitment admin | 70% reduction in manual tasks |
| Improve candidate response time | Under 5 minutes from application to acknowledgement |
| Centralise candidate data | Single AlloyDB instance as source of truth |
| Automate scheduling | Zero manual calendar management for interviews |
| Demonstrate ADK multi-agent coordination | All 5 hackathon requirements met |

---

## 4. Scope

### In scope
- Job description generation and storage
- Candidate profile creation and pipeline tracking
- Interview scheduling via Google Calendar MCP
- Email communication via Gmail MCP
- Structured data storage and retrieval via AlloyDB
- Multi-agent orchestration via Google ADK
- REST API deployment on Cloud Run

### Out of scope
- Resume parsing from uploaded PDFs
- Video interview integration
- Payroll or offer letter generation
- Integration with LinkedIn or external job boards

---

## 5. System Architecture

```
User (Recruiter) via Cloud Run API
            │
            ▼
┌───────────────────────────┐
│      primary_agent        │
│      Gemini 2.5 Flash     │
│  Understands intent and   │
│  coordinates sub-agents   │
└──┬────┬────┬────┬─────────┘
   │    │    │    │
   ▼    ▼    ▼    ▼
  JD  Candi- Sched- Email
Agent  date   ule   Agent
       Agent  Agent
   │    │    │    │
   └────┴────┴────┘
            │
            ▼
┌───────────────────────────┐
│        AlloyDB            │
│  (PostgreSQL-compatible)  │
│  jobs · candidates ·      │
│  communications · logs    │
└───────────────────────────┘
            │
            ▼
   Google Calendar MCP
   Gmail MCP
            │
            ▼
      Cloud Run API
```

---

## 6. Agent Breakdown

### 6.1 Primary Agent (`primary_agent`)
- Entry point for all user interactions
- Understands natural language instructions
- Breaks complex requests into sub-tasks
- Delegates to appropriate sub-agents
- Synthesises final response back to user

### 6.2 JD Agent (`jd_agent`)
- Drafts job descriptions from a role title and requirements
- Stores and retrieves JDs from AlloyDB `jobs` table
- Updates JDs based on recruiter feedback

**Tools:**
- `create_job()` — inserts JD into AlloyDB
- `get_job()` — retrieves JD by job ID
- `update_job()` — updates existing JD record
- `list_jobs()` — returns all open positions

### 6.3 Candidate Agent (`candidate_agent`)
- Creates and manages candidate profiles in AlloyDB
- Updates candidate status through the hiring pipeline
- Retrieves full pipeline view on request

**Status pipeline:**
```
Applied → Screening → Interview → Offer → Hired / Rejected
```

**Tools:**
- `add_candidate()` — inserts candidate into AlloyDB
- `update_status()` — updates candidate stage
- `get_pipeline()` — returns all candidates with current status
- `get_candidate()` — retrieves single candidate by ID

### 6.4 Schedule Agent (`schedule_agent`)
- Schedules interview slots on Google Calendar
- Sends calendar invites to candidates and interviewers
- Cancels or reschedules interviews on request

**Tools:**
- Google Calendar MCP — `create_event()`, `list_events()`, `delete_event()`

### 6.5 Email Agent (`email_agent`)
- Drafts and sends personalised emails to candidates
- Handles acknowledgement, interview invite, rejection, and offer emails
- Logs all sent communications in AlloyDB `communications` table

**Tools:**
- Gmail MCP — `send_email()`, `draft_email()`
- `log_communication()` — inserts email record into AlloyDB

---

## 7. Database Schema (AlloyDB / PostgreSQL)

### Table: `jobs`
```sql
CREATE TABLE jobs (
    job_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title         VARCHAR(255) NOT NULL,
    description   TEXT,
    requirements  TEXT[],
    status        VARCHAR(50) DEFAULT 'open',
    created_at    TIMESTAMP DEFAULT NOW(),
    updated_at    TIMESTAMP DEFAULT NOW()
);
```

### Table: `candidates`
```sql
CREATE TABLE candidates (
    candidate_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                  VARCHAR(255) NOT NULL,
    email                 VARCHAR(255) UNIQUE NOT NULL,
    phone                 VARCHAR(20),
    job_id                UUID REFERENCES jobs(job_id),
    status                VARCHAR(50) DEFAULT 'Applied',
    interview_scheduled   BOOLEAN DEFAULT FALSE,
    interview_datetime    TIMESTAMP,
    notes                 TEXT,
    created_at            TIMESTAMP DEFAULT NOW(),
    updated_at            TIMESTAMP DEFAULT NOW()
);
```

### Table: `communications`
```sql
CREATE TABLE communications (
    comm_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id  UUID REFERENCES candidates(candidate_id),
    type          VARCHAR(100),
    subject       VARCHAR(255),
    body          TEXT,
    sent_at       TIMESTAMP DEFAULT NOW()
);
```

### Table: `interview_logs`
```sql
CREATE TABLE interview_logs (
    log_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id      UUID REFERENCES candidates(candidate_id),
    calendar_event_id VARCHAR(255),
    scheduled_at      TIMESTAMP,
    interviewer       VARCHAR(255),
    status            VARCHAR(50) DEFAULT 'scheduled',
    created_at        TIMESTAMP DEFAULT NOW()
);
```

---

## 8. User Stories

| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| US-01 | Recruiter | Generate a JD for a role by describing it | I don't have to write it from scratch |
| US-02 | Recruiter | Add a new candidate to the system | I can track them through the pipeline |
| US-03 | Recruiter | Schedule an interview with a candidate | It appears on both our calendars automatically |
| US-04 | Recruiter | Send an acknowledgement email to a candidate | They know their application was received |
| US-05 | Recruiter | See the full candidate pipeline | I know who is at which stage |
| US-06 | Recruiter | Update a candidate's status | The tracker stays current |
| US-07 | Recruiter | Send a rejection email | The candidate is informed professionally |
| US-08 | Recruiter | Reschedule an interview | Calendar is updated without manual work |

---

## 9. Sample Workflows

### Workflow 1 — New job opening
```
User: "Create a JD for a Senior Python Engineer
       with FastAPI and AWS experience"

primary_agent → jd_agent
jd_agent → drafts JD using Gemini
jd_agent → inserts record into AlloyDB jobs table
Response: "JD created. Job ID: JOB-001"
```

### Workflow 2 — New candidate application
```
User: "Add candidate Priya Sharma, email priya@gmail.com,
       applying for Senior Python Engineer"

primary_agent → candidate_agent + email_agent
candidate_agent → inserts into AlloyDB candidates table
email_agent → sends acknowledgement via Gmail MCP
candidate_agent → updates status to "Applied"
Response: "Candidate added, acknowledgement email sent"
```

### Workflow 3 — Schedule interview
```
User: "Schedule an interview with Priya Sharma
       on April 10th at 3pm"

primary_agent → schedule_agent + email_agent + candidate_agent
schedule_agent → creates event via Google Calendar MCP
email_agent → sends interview invite via Gmail MCP
candidate_agent → updates status to "Interview Scheduled"
interview_logs → inserts record into AlloyDB
Response: "Interview scheduled, invite sent, status updated"
```

### Workflow 4 — View pipeline
```
User: "Show me the current hiring pipeline"

primary_agent → candidate_agent
candidate_agent → queries AlloyDB candidates table
Response: Structured table of all candidates with status
```

---

## 10. API Endpoints (Cloud Run)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/run` | Send message to primary agent |
| GET | `/pipeline` | Get full candidate pipeline from AlloyDB |
| GET | `/jobs` | List all open jobs from AlloyDB |
| GET | `/candidate/{id}` | Get single candidate details |

---

## 11. Tech Stack

| Component | Technology |
|-----------|-----------|
| Agent framework | Google ADK |
| LLM | Gemini 2.5 Flash |
| LLM backend | Vertex AI |
| Primary agent | ADK `Agent` |
| Sub-agents | ADK `SequentialAgent` |
| Database | Google AlloyDB (PostgreSQL-compatible) |
| DB connector | `asyncpg` / `sqlalchemy` + Cloud SQL Python Connector |
| Calendar integration | Google Calendar MCP |
| Email integration | Gmail MCP |
| Deployment | Google Cloud Run |
| Container registry | Artifact Registry |
| Secret management | Google Secret Manager |
| Monitoring | Cloud Logging |
| Language | Python 3.12 |

---

## 12. Non-Functional Requirements

| Requirement | Target |
|-------------|--------|
| Response time | Under 10 seconds per agent interaction |
| Availability | 99.9% via Cloud Run autoscaling |
| Scalability | Scales to zero when idle, scales up on demand |
| Security | Secrets via Secret Manager, IAM service accounts, AlloyDB private IP |
| Cost | Pay-per-request Cloud Run, AlloyDB trial credits for MVP |

---

## 13. Why AlloyDB over Firestore

| Factor | Firestore | AlloyDB |
|--------|-----------|---------|
| Data model | NoSQL document | PostgreSQL relational |
| Complex queries | Limited | Full SQL support |
| Joins across tables | Not supported | Native SQL joins |
| Enterprise readiness | Medium | High |
| Google-native | Yes | Yes |
| Hackathon impression | Standard | Strong ⭐ |
| Pipeline queries | Requires workarounds | Simple SELECT + JOIN |

AlloyDB allows you to run queries like:

```sql
SELECT c.name, c.status, j.title
FROM candidates c
JOIN jobs j ON c.job_id = j.job_id
WHERE c.status = 'Interview'
ORDER BY c.created_at DESC;
```

This is far cleaner than equivalent Firestore queries and demonstrates stronger backend engineering.

---

## 14. Hackathon Requirement Mapping

| Hackathon Requirement | How it is met |
|-----------------------|---------------|
| Primary agent coordinating sub-agents | `primary_agent` delegates to 4 sub-agents |
| Store and retrieve structured data from a database | AlloyDB stores jobs, candidates, communications, logs |
| Integrate multiple tools via MCP | Google Calendar MCP + Gmail MCP |
| Handle multi-step workflows | Workflows 1-4 span multiple agents and tools |
| Deploy as API-based system | Deployed on Cloud Run with REST endpoints |

---

## 15. Milestones

| Phase | Deliverable | Target |
|-------|-------------|--------|
| Phase 1 | Project setup + AlloyDB instance + schema | Day 1 |
| Phase 2 | JD Agent + Candidate Agent with AlloyDB | Day 2 |
| Phase 3 | Schedule Agent via Google Calendar MCP | Day 3 |
| Phase 4 | Email Agent via Gmail MCP | Day 4 |
| Phase 5 | Primary agent orchestration + testing | Day 5 |
| Phase 6 | Cloud Run deployment + AlloyDB connectivity | Day 6 |
| Phase 7 | Documentation + submission | Day 7 |Good choice — AlloyDB is a stronger technical signal for a Google hackathon since it's Google's enterprise-grade PostgreSQL-compatible database. Here's the updated PRD with AlloyDB replacing Firestore everywhere:

---

# Product Requirements Document
## AI Hiring Assistant
**Version:** 1.1
**Date:** April 2026
**Author:** Sanket Ughadmathe

---

## 1. Executive Summary

AI Hiring Assistant is a multi-agent AI system built on Google ADK and Gemini 2.5 Flash that automates end-to-end recruitment workflows. It coordinates specialised sub-agents to handle job description drafting, candidate tracking, interview scheduling, and email communication — all through a single conversational interface deployed on Google Cloud Run, with structured data persisted in Google AlloyDB.

---

## 2. Problem Statement

Hiring is one of the most time-consuming and coordination-heavy processes in any organisation. Recruiters and hiring managers spend hours drafting job descriptions, scheduling interviews, sending follow-up emails, and manually tracking candidate status — all across disconnected tools.

This leads to:
- Slow hiring cycles due to back-and-forth scheduling and manual follow-ups
- Poor candidate experience from delayed responses and missed communications
- Recruiter burnout from repetitive administrative tasks
- No single source of truth for candidate status and pipeline visibility

**Target users:** Small to mid-sized startups and tech teams without dedicated ATS tooling.

---

## 3. Goals and Objectives

| Goal | Metric |
|------|--------|
| Reduce time spent on recruitment admin | 70% reduction in manual tasks |
| Improve candidate response time | Under 5 minutes from application to acknowledgement |
| Centralise candidate data | Single AlloyDB instance as source of truth |
| Automate scheduling | Zero manual calendar management for interviews |
| Demonstrate ADK multi-agent coordination | All 5 hackathon requirements met |

---

## 4. Scope

### In scope
- Job description generation and storage
- Candidate profile creation and pipeline tracking
- Interview scheduling via Google Calendar MCP
- Email communication via Gmail MCP
- Structured data storage and retrieval via AlloyDB
- Multi-agent orchestration via Google ADK
- REST API deployment on Cloud Run

### Out of scope
- Resume parsing from uploaded PDFs
- Video interview integration
- Payroll or offer letter generation
- Integration with LinkedIn or external job boards

---

## 5. System Architecture

```
User (Recruiter) via Cloud Run API
            │
            ▼
┌───────────────────────────┐
│      primary_agent        │
│      Gemini 2.5 Flash     │
│  Understands intent and   │
│  coordinates sub-agents   │
└──┬────┬────┬────┬─────────┘
   │    │    │    │
   ▼    ▼    ▼    ▼
  JD  Candi- Sched- Email
Agent  date   ule   Agent
       Agent  Agent
   │    │    │    │
   └────┴────┴────┘
            │
            ▼
┌───────────────────────────┐
│        AlloyDB            │
│  (PostgreSQL-compatible)  │
│  jobs · candidates ·      │
│  communications · logs    │
└───────────────────────────┘
            │
            ▼
   Google Calendar MCP
   Gmail MCP
            │
            ▼
      Cloud Run API
```

---

## 6. Agent Breakdown

### 6.1 Primary Agent (`primary_agent`)
- Entry point for all user interactions
- Understands natural language instructions
- Breaks complex requests into sub-tasks
- Delegates to appropriate sub-agents
- Synthesises final response back to user

### 6.2 JD Agent (`jd_agent`)
- Drafts job descriptions from a role title and requirements
- Stores and retrieves JDs from AlloyDB `jobs` table
- Updates JDs based on recruiter feedback

**Tools:**
- `create_job()` — inserts JD into AlloyDB
- `get_job()` — retrieves JD by job ID
- `update_job()` — updates existing JD record
- `list_jobs()` — returns all open positions

### 6.3 Candidate Agent (`candidate_agent`)
- Creates and manages candidate profiles in AlloyDB
- Updates candidate status through the hiring pipeline
- Retrieves full pipeline view on request

**Status pipeline:**
```
Applied → Screening → Interview → Offer → Hired / Rejected
```

**Tools:**
- `add_candidate()` — inserts candidate into AlloyDB
- `update_status()` — updates candidate stage
- `get_pipeline()` — returns all candidates with current status
- `get_candidate()` — retrieves single candidate by ID

### 6.4 Schedule Agent (`schedule_agent`)
- Schedules interview slots on Google Calendar
- Sends calendar invites to candidates and interviewers
- Cancels or reschedules interviews on request

**Tools:**
- Google Calendar MCP — `create_event()`, `list_events()`, `delete_event()`

### 6.5 Email Agent (`email_agent`)
- Drafts and sends personalised emails to candidates
- Handles acknowledgement, interview invite, rejection, and offer emails
- Logs all sent communications in AlloyDB `communications` table

**Tools:**
- Gmail MCP — `send_email()`, `draft_email()`
- `log_communication()` — inserts email record into AlloyDB

---

## 7. Database Schema (AlloyDB / PostgreSQL)

### Table: `jobs`
```sql
CREATE TABLE jobs (
    job_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title         VARCHAR(255) NOT NULL,
    description   TEXT,
    requirements  TEXT[],
    status        VARCHAR(50) DEFAULT 'open',
    created_at    TIMESTAMP DEFAULT NOW(),
    updated_at    TIMESTAMP DEFAULT NOW()
);
```

### Table: `candidates`
```sql
CREATE TABLE candidates (
    candidate_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                  VARCHAR(255) NOT NULL,
    email                 VARCHAR(255) UNIQUE NOT NULL,
    phone                 VARCHAR(20),
    job_id                UUID REFERENCES jobs(job_id),
    status                VARCHAR(50) DEFAULT 'Applied',
    interview_scheduled   BOOLEAN DEFAULT FALSE,
    interview_datetime    TIMESTAMP,
    notes                 TEXT,
    created_at            TIMESTAMP DEFAULT NOW(),
    updated_at            TIMESTAMP DEFAULT NOW()
);
```

### Table: `communications`
```sql
CREATE TABLE communications (
    comm_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id  UUID REFERENCES candidates(candidate_id),
    type          VARCHAR(100),
    subject       VARCHAR(255),
    body          TEXT,
    sent_at       TIMESTAMP DEFAULT NOW()
);
```

### Table: `interview_logs`
```sql
CREATE TABLE interview_logs (
    log_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id      UUID REFERENCES candidates(candidate_id),
    calendar_event_id VARCHAR(255),
    scheduled_at      TIMESTAMP,
    interviewer       VARCHAR(255),
    status            VARCHAR(50) DEFAULT 'scheduled',
    created_at        TIMESTAMP DEFAULT NOW()
);
```

---

## 8. User Stories

| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| US-01 | Recruiter | Generate a JD for a role by describing it | I don't have to write it from scratch |
| US-02 | Recruiter | Add a new candidate to the system | I can track them through the pipeline |
| US-03 | Recruiter | Schedule an interview with a candidate | It appears on both our calendars automatically |
| US-04 | Recruiter | Send an acknowledgement email to a candidate | They know their application was received |
| US-05 | Recruiter | See the full candidate pipeline | I know who is at which stage |
| US-06 | Recruiter | Update a candidate's status | The tracker stays current |
| US-07 | Recruiter | Send a rejection email | The candidate is informed professionally |
| US-08 | Recruiter | Reschedule an interview | Calendar is updated without manual work |

---

## 9. Sample Workflows

### Workflow 1 — New job opening
```
User: "Create a JD for a Senior Python Engineer
       with FastAPI and AWS experience"

primary_agent → jd_agent
jd_agent → drafts JD using Gemini
jd_agent → inserts record into AlloyDB jobs table
Response: "JD created. Job ID: JOB-001"
```

### Workflow 2 — New candidate application
```
User: "Add candidate Priya Sharma, email priya@gmail.com,
       applying for Senior Python Engineer"

primary_agent → candidate_agent + email_agent
candidate_agent → inserts into AlloyDB candidates table
email_agent → sends acknowledgement via Gmail MCP
candidate_agent → updates status to "Applied"
Response: "Candidate added, acknowledgement email sent"
```

### Workflow 3 — Schedule interview
```
User: "Schedule an interview with Priya Sharma
       on April 10th at 3pm"

primary_agent → schedule_agent + email_agent + candidate_agent
schedule_agent → creates event via Google Calendar MCP
email_agent → sends interview invite via Gmail MCP
candidate_agent → updates status to "Interview Scheduled"
interview_logs → inserts record into AlloyDB
Response: "Interview scheduled, invite sent, status updated"
```

### Workflow 4 — View pipeline
```
User: "Show me the current hiring pipeline"

primary_agent → candidate_agent
candidate_agent → queries AlloyDB candidates table
Response: Structured table of all candidates with status
```

---

## 10. API Endpoints (Cloud Run)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/run` | Send message to primary agent |
| GET | `/pipeline` | Get full candidate pipeline from AlloyDB |
| GET | `/jobs` | List all open jobs from AlloyDB |
| GET | `/candidate/{id}` | Get single candidate details |

---

## 11. Tech Stack

| Component | Technology |
|-----------|-----------|
| Agent framework | Google ADK |
| LLM | Gemini 2.5 Flash |
| LLM backend | Vertex AI |
| Primary agent | ADK `Agent` |
| Sub-agents | ADK `SequentialAgent` |
| Database | Google AlloyDB (PostgreSQL-compatible) |
| DB connector | `asyncpg` / `sqlalchemy` + Cloud SQL Python Connector |
| Calendar integration | Google Calendar MCP |
| Email integration | Gmail MCP |
| Deployment | Google Cloud Run |
| Container registry | Artifact Registry |
| Secret management | Google Secret Manager |
| Monitoring | Cloud Logging |
| Language | Python 3.12 |

---

## 12. Non-Functional Requirements

| Requirement | Target |
|-------------|--------|
| Response time | Under 10 seconds per agent interaction |
| Availability | 99.9% via Cloud Run autoscaling |
| Scalability | Scales to zero when idle, scales up on demand |
| Security | Secrets via Secret Manager, IAM service accounts, AlloyDB private IP |
| Cost | Pay-per-request Cloud Run, AlloyDB trial credits for MVP |

---

## 13. Why AlloyDB over Firestore

| Factor | Firestore | AlloyDB |
|--------|-----------|---------|
| Data model | NoSQL document | PostgreSQL relational |
| Complex queries | Limited | Full SQL support |
| Joins across tables | Not supported | Native SQL joins |
| Enterprise readiness | Medium | High |
| Google-native | Yes | Yes |
| Hackathon impression | Standard | Strong ⭐ |
| Pipeline queries | Requires workarounds | Simple SELECT + JOIN |

AlloyDB allows you to run queries like:

```sql
SELECT c.name, c.status, j.title
FROM candidates c
JOIN jobs j ON c.job_id = j.job_id
WHERE c.status = 'Interview'
ORDER BY c.created_at DESC;
```

This is far cleaner than equivalent Firestore queries and demonstrates stronger backend engineering.

---

## 14. Hackathon Requirement Mapping

| Hackathon Requirement | How it is met |
|-----------------------|---------------|
| Primary agent coordinating sub-agents | `primary_agent` delegates to 4 sub-agents |
| Store and retrieve structured data from a database | AlloyDB stores jobs, candidates, communications, logs |
| Integrate multiple tools via MCP | Google Calendar MCP + Gmail MCP |
| Handle multi-step workflows | Workflows 1-4 span multiple agents and tools |
| Deploy as API-based system | Deployed on Cloud Run with REST endpoints |

---

## 15. Milestones

| Phase | Deliverable | Target |
|-------|-------------|--------|
| Phase 1 | Project setup + AlloyDB instance + schema | Day 1 |
| Phase 2 | JD Agent + Candidate Agent with AlloyDB | Day 2 |
| Phase 3 | Schedule Agent via Google Calendar MCP | Day 3 |
| Phase 4 | Email Agent via Gmail MCP | Day 4 |
| Phase 5 | Primary agent orchestration + testing | Day 5 |
| Phase 6 | Cloud Run deployment + AlloyDB connectivity | Day 6 |
| Phase 7 | Documentation + submission | Day 7 |
