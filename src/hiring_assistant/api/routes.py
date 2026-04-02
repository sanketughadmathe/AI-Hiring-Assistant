"""
API routes for the AI Hiring Assistant.

Endpoints:
    POST /run              — Send a message to the primary agent
    GET  /pipeline         — Get full candidate pipeline
    GET  /jobs             — List all open jobs
    GET  /candidate/{id}   — Get single candidate details
    GET  /health           — Health check
"""

import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from hiring_assistant.db.connection import get_db_pool

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class AgentRequest(BaseModel):
    """Request body for the /run endpoint."""

    user_id: str = Field(..., description="Recruiter user ID")
    session_id: str = Field(..., description="Session ID for multi-turn context")
    message: str = Field(..., description="Natural language instruction to the agent")


class AgentResponse(BaseModel):
    """Response body from the /run endpoint."""

    session_id: str
    response: str
    agent_name: str = "primary_agent"


class JobResponse(BaseModel):
    """Single job record."""

    job_id: str
    title: str
    description: str | None = None
    requirements: list[str] | None = None
    status: str
    created_at: str
    updated_at: str


class CandidateResponse(BaseModel):
    """Single candidate record."""

    candidate_id: str
    name: str
    email: str
    phone: str | None = None
    job_id: str | None = None
    job_title: str | None = None
    status: str
    interview_scheduled: bool
    interview_datetime: str | None = None
    notes: str | None = None
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint for Cloud Run."""
    return {"status": "healthy", "service": "ai-hiring-assistant"}


@router.post("/run", response_model=AgentResponse, tags=["Agent"])
async def run_agent(request: AgentRequest):
    """
    Send a natural language message to the primary agent.

    The agent will understand the intent and delegate to the appropriate
    sub-agent (JD, Candidate, Schedule, Email).
    """
    # TODO: Wire up ADK primary agent invocation in Epic 5
    logger.info(
        f"Agent request: user={request.user_id}, "
        f"session={request.session_id}, message='{request.message[:50]}...'"
    )
    return AgentResponse(
        session_id=request.session_id,
        response=f"[STUB] Received: {request.message}",
        agent_name="primary_agent",
    )


@router.get("/pipeline", response_model=list[CandidateResponse], tags=["Pipeline"])
async def get_pipeline():
    """
    Get the full candidate pipeline.

    Returns all candidates with their current status and associated job title.
    """
    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT c.candidate_id, c.name, c.email, c.phone,
                       c.job_id, j.title as job_title,
                       c.status, c.interview_scheduled, c.interview_datetime,
                       c.notes, c.created_at, c.updated_at
                FROM candidates c
                LEFT JOIN jobs j ON c.job_id = j.job_id
                ORDER BY c.created_at DESC
                """
            )
            return [
                CandidateResponse(
                    candidate_id=str(row["candidate_id"]),
                    name=row["name"],
                    email=row["email"],
                    phone=row["phone"],
                    job_id=str(row["job_id"]) if row["job_id"] else None,
                    job_title=row["job_title"],
                    status=row["status"],
                    interview_scheduled=row["interview_scheduled"],
                    interview_datetime=(
                        row["interview_datetime"].isoformat()
                        if row["interview_datetime"]
                        else None
                    ),
                    notes=row["notes"],
                    created_at=row["created_at"].isoformat(),
                    updated_at=row["updated_at"].isoformat(),
                )
                for row in rows
            ]
    except Exception as e:
        logger.error(f"Failed to fetch pipeline: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch pipeline")


@router.get("/jobs", response_model=list[JobResponse], tags=["Jobs"])
async def list_jobs():
    """List all jobs from AlloyDB."""
    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT job_id, title, description, requirements,
                       status, created_at, updated_at
                FROM jobs
                ORDER BY created_at DESC
                """
            )
            return [
                JobResponse(
                    job_id=str(row["job_id"]),
                    title=row["title"],
                    description=row["description"],
                    requirements=row["requirements"],
                    status=row["status"],
                    created_at=row["created_at"].isoformat(),
                    updated_at=row["updated_at"].isoformat(),
                )
                for row in rows
            ]
    except Exception as e:
        logger.error(f"Failed to fetch jobs: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch jobs")


@router.get(
    "/candidate/{candidate_id}",
    response_model=CandidateResponse,
    tags=["Candidates"],
)
async def get_candidate(candidate_id: UUID):
    """Get a single candidate by ID with their associated job title."""
    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT c.candidate_id, c.name, c.email, c.phone,
                       c.job_id, j.title as job_title,
                       c.status, c.interview_scheduled, c.interview_datetime,
                       c.notes, c.created_at, c.updated_at
                FROM candidates c
                LEFT JOIN jobs j ON c.job_id = j.job_id
                WHERE c.candidate_id = $1
                """,
                candidate_id,
            )
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Candidate {candidate_id} not found",
                )
            return CandidateResponse(
                candidate_id=str(row["candidate_id"]),
                name=row["name"],
                email=row["email"],
                phone=row["phone"],
                job_id=str(row["job_id"]) if row["job_id"] else None,
                job_title=row["job_title"],
                status=row["status"],
                interview_scheduled=row["interview_scheduled"],
                interview_datetime=(
                    row["interview_datetime"].isoformat()
                    if row["interview_datetime"]
                    else None
                ),
                notes=row["notes"],
                created_at=row["created_at"].isoformat(),
                updated_at=row["updated_at"].isoformat(),
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch candidate {candidate_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch candidate")
