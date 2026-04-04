# AI Hiring Assistant 🤖

> Multi-agent AI system that automates end-to-end recruitment workflows — built on **Google ADK**, **Gemini 2.5 Flash**, and **AlloyDB**.

## Overview

AI Hiring Assistant coordinates specialised sub-agents to handle:
- **Job Description Drafting** — Generate professional JDs from natural language
- **Candidate Tracking** — Full pipeline management (Applied → Hired/Rejected)
- **Interview Scheduling** — Google Calendar integration via MCP
- **Email Communication** — Automated candidate emails via Gmail MCP

All through a single conversational interface, deployed on **Google Cloud Run**.

## Architecture

```
User (Recruiter) → Cloud Run API
                      │
                      ▼
                primary_agent (Gemini 2.5 Flash)
               ┌────┬────┬────┬────┐
               ▼    ▼    ▼    ▼
             JD   Cand  Sched Email
            Agent Agent Agent Agent
               │    │    │    │
               └────┴────┴────┘
                      │
                      ▼
                  AlloyDB (PostgreSQL)
                  + Google Calendar MCP
                  + Gmail MCP
```

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Agent Framework | Google ADK 1.14.0 |
| LLM | Gemini 2.5 Flash (Vertex AI) |
| Database | Google AlloyDB |
| API | FastAPI + Uvicorn |
| Calendar | Google Calendar MCP |
| Email | Gmail MCP |
| Deployment | Google Cloud Run |
| Language | Python 3.12 |

## Quick Start

### Prerequisites
- Python 3.12+
- Google Cloud project with billing enabled
- AlloyDB instance provisioned
- Google API key for Gemini

### Setup

```bash
# Clone
git clone https://github.com/your-username/AI-Hiring-Assistant.git
cd AI-Hiring-Assistant

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your credentials

# Run the schema migration against AlloyDB
# (use psql or a DB client to execute the SQL)
psql -f src/hiring_assistant/db/migrations/001_initial_schema.sql

# Start the dev server
uvicorn hiring_assistant.main:app --reload --host 0.0.0.0 --port 8080
```

### Run with Docker

```bash
docker compose up -d
docker run --rm -p 8000:8080 -e DATABASE_URL="postgresql://postgres:postgres@host.docker.internal:5432/hiring_assistant" -e GOOGLE_API_KEY="$(grep GOOGLE_API_KEY .env | cut -d= -f2)" hiring-assistant:latest
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/run` | Send message to primary agent |
| `GET` | `/pipeline` | Get full candidate pipeline |
| `GET` | `/jobs` | List all open jobs |
| `GET` | `/candidate/{id}` | Get single candidate details |
| `GET` | `/health` | Health check |

## Project Structure

```
src/hiring_assistant/
├── main.py              # FastAPI entry point
├── config.py            # Pydantic settings
├── db/
│   ├── connection.py    # AlloyDB connection pool
│   ├── models.py        # SQLAlchemy ORM models
│   └── migrations/      # SQL schema files
├── agents/              # ADK agent definitions
├── tools/               # Agent tool functions
├── api/
│   └── routes.py        # REST API endpoints
└── prompts/             # Agent system prompts
```

## License

MIT

## Author

**Sanket Ughadmathe**