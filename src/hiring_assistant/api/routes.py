"""
FastAPI Routes for the Hiring Assistant.
"""

import json
import asyncpg
from collections.abc import Mapping
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from typing import Optional, Dict, Any, List, Tuple

from google.genai import types

from hiring_assistant.config import settings
from hiring_assistant.tools.job_tools import (
    create_job_record,
    delete_job_record,
    get_job_record,
    list_jobs,
    list_jobs_records,
    update_job,
)
from hiring_assistant.services.jd_polish import JdPolishOutput, polish_jd
from hiring_assistant.services.resume_embeddings import reindex_candidate_resume
from hiring_assistant.services.analytics import fetch_analytics_dashboard
from hiring_assistant.services.candidate_screening import (
    rank_screenings_for_job,
    screen_candidate_apply_background,
)
from hiring_assistant.services.pdf_resume import extract_text_from_pdf_bytes
from hiring_assistant.tools.candidate_tools import (
    ALLOWED_CANDIDATE_STATUSES,
    delete_candidate_record,
    get_candidate,
    get_candidate_record,
    get_pipeline,
    get_pipeline_rows,
    insert_candidate_record,
    patch_candidate_record,
)
from hiring_assistant.validation.candidate_fields import (
    normalize_phone_for_storage,
    normalize_phone_optional,
    validate_candidate_email,
    validate_phone_normalized,
)

import logging

logger = logging.getLogger(__name__)

router = APIRouter()


def _format_tool_payload_value(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False, default=str)
    return str(val).strip()


def _coerce_response_mapping(resp: Any) -> Optional[dict[str, Any]]:
    if resp is None:
        return None
    if isinstance(resp, dict):
        return resp
    if isinstance(resp, Mapping):
        return dict(resp)
    if hasattr(resp, "model_dump"):
        try:
            dumped = resp.model_dump(mode="python")
            return dumped if isinstance(dumped, dict) else None
        except Exception:
            return None
    return None


def _string_from_function_response(fr) -> str:
    """Serialize a tool result from a Gemini FunctionResponse for chat display."""
    if fr is None:
        return ""
    resp = getattr(fr, "response", None)
    resp = _coerce_response_mapping(resp) or resp
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp.strip()
    if not isinstance(resp, dict):
        return str(resp).strip()

    if "output" in resp:
        body = _format_tool_payload_value(resp["output"])
        if body:
            return body
    if "result" in resp:
        body = _format_tool_payload_value(resp["result"])
        if body:
            return body
    if "error" in resp and resp["error"] is not None:
        return f"Error: {resp['error']}"

    non_null = {k: v for k, v in resp.items() if v is not None}
    if len(non_null) == 1:
        return _format_tool_payload_value(next(iter(non_null.values())))
    if non_null:
        return json.dumps(non_null, ensure_ascii=False, default=str)
    return ""


def _extract_reply_from_adk_event(event: Any) -> Tuple[str, str]:
    """From one ADK Event: (latest non-partial text, latest tool output string)."""
    last_text = ""
    last_tool = ""
    skip_partial_text = getattr(event, "partial", None) is True

    get_frs = getattr(event, "get_function_responses", None)
    if callable(get_frs):
        for fr in get_frs():
            t = _string_from_function_response(fr)
            if t:
                last_tool = t

    # Always scan parts for function_response. `get_function_responses()` only
    # reads `content`, not `message`, and we must not skip tool payloads on
    # partial streaming chunks.
    for parts_attr in ("content", "message"):
        container = getattr(event, parts_attr, None)
        parts = getattr(container, "parts", None) if container else None
        if not parts:
            continue
        for part in parts:
            fr = getattr(part, "function_response", None)
            if fr:
                t = _string_from_function_response(fr)
                if t:
                    last_tool = t
            if not skip_partial_text:
                tx = getattr(part, "text", None)
                if tx:
                    last_text = tx

    return last_text, last_tool


async def _try_fallback_tool_response(message: str) -> Optional[str]:
    """
    If the model/tools ran but the streamed ADK events had no extractable text,
    answer simple read-only questions by calling the same DB helpers the tools use.
    """
    norm = (message or "").lower()
    try:
        if "pipeline" in norm and any(
            t in norm
            for t in (
                "show",
                "see",
                "view",
                "list",
                "current",
                "give",
                "display",
                "tell me",
                "what's",
                "what is",
            )
        ):
            return await get_pipeline(None)
        if "job" in norm and any(
            t in norm for t in ("show", "list", "all", "every", "what", "which")
        ):
            if "open" in norm and "closed" not in norm and "draft" not in norm:
                return await list_jobs("open")
            return await list_jobs(None)
    except Exception as exc:
        logger.warning("Chat fallback DB read failed: %s", exc)
    return None


def _is_placeholder_assistant_text(text: str) -> bool:
    """True when the model emitted junk JSON instead of a real reply (common with tool turns)."""
    if text is None:
        return True
    t = str(text).strip()
    if not t:
        return True
    if t in ("{}", "null", "None", "[]"):
        return True
    if (t.startswith("{") or t.startswith("[")) and (t.endswith("}") or t.endswith("]")):
        try:
            parsed = json.loads(t)
        except json.JSONDecodeError:
            return False
        if parsed is None:
            return True
        if isinstance(parsed, list) and len(parsed) == 0:
            return True
        if isinstance(parsed, dict):
            if not parsed:
                return True
            if list(parsed.keys()) == ["result"] and parsed.get("result") is None:
                return True
            if list(parsed.keys()) == ["output"] and parsed.get("output") is None:
                return True
    return False

# -----------------
# Request Models
# -----------------
class RunRequest(BaseModel):
    message: str
    session_id: str
    user_id: Optional[str] = "default_user"

class RunResponse(BaseModel):
    response: str
    session_id: str


class CreateCandidateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., max_length=255)
    job_id: str = Field(..., min_length=1)
    phone: Optional[str] = Field(default=None, max_length=40)


class CreateCandidateResponse(BaseModel):
    message: str
    candidate_id: str


class DeleteCandidateResponse(BaseModel):
    message: str


class ScreeningScoreWeights(BaseModel):
    """Weights used in final score = 100 * sum(weight_i * component_i)."""

    skill_match: float
    experience_match: float
    project_match: float
    semantic_match: float


class CandidateScreeningDetail(BaseModel):
    """Screening row for the candidate's linked job (explainability)."""

    score: float
    decision: str
    skill_match: float
    experience_match: float
    project_match: float
    semantic_match: float
    reasoning: str = ""
    strengths: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    updated_at: Optional[str] = None
    score_weights: ScreeningScoreWeights


class CandidateDetailResponse(BaseModel):
    candidate_id: str
    name: str
    email: str
    phone: str = ""
    job_id: Optional[str] = None
    job_title: Optional[str] = None
    status: str
    interview_scheduled: bool
    interview_datetime: Optional[str] = None
    notes: str = ""
    resume_text: str = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    screening_duration_ms: Optional[int] = None
    screening: Optional[CandidateScreeningDetail] = None


class UploadResumePdfResponse(BaseModel):
    """PDF parsed locally; text stored on candidate and reindex queued."""

    message: str
    extracted_chars: int
    candidate: CandidateDetailResponse


class PatchCandidateRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=40)
    status: Optional[str] = Field(default=None, max_length=50)
    notes: Optional[str] = Field(default=None)
    resume_text: Optional[str] = Field(default=None)
    job_id: Optional[str] = Field(default=None, max_length=36)

    @field_validator("job_id", mode="before")
    @classmethod
    def empty_job_id_to_none(cls, v: Any) -> Any:
        if v == "":
            return None
        return v

    @field_validator("status")
    @classmethod
    def validate_status_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if v not in ALLOWED_CANDIDATE_STATUSES:
            raise ValueError(
                f"status must be one of: {', '.join(sorted(ALLOWED_CANDIDATE_STATUSES))}"
            )
        return v


ALLOWED_JOB_STATUSES = frozenset({"open", "closed", "draft", "paused"})


class PatchJobRequest(BaseModel):
    """Update job fields; currently supports status (open / closed / draft / paused)."""

    status: str = Field(..., min_length=1, max_length=50)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        s = v.strip().lower()
        if s not in ALLOWED_JOB_STATUSES:
            raise ValueError(
                f"status must be one of: {', '.join(sorted(ALLOWED_JOB_STATUSES))}"
            )
        return s


class PatchJobResponse(BaseModel):
    message: str


class CreateJobRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    requirements: List[str] = Field(default_factory=list)


class JobBiasFlag(BaseModel):
    phrase: str = ""
    category: str = ""
    reason: str = ""
    suggestion: str = ""


class CreateJobResponse(BaseModel):
    message: str
    job_id: str
    bias_detected: bool = False
    bias_score: int = 0
    bias_flags: List[JobBiasFlag] = Field(default_factory=list)
    bias_summary: str = ""


class JobDetailResponse(BaseModel):
    job_id: str
    title: str
    description: str
    requirements: List[str]
    status: str
    bias_detected: bool = False
    bias_score: int = 0
    bias_flags: List[JobBiasFlag] = Field(default_factory=list)
    bias_summary: str = ""
    bias_checked_at: Optional[str] = None


class DeleteJobResponse(BaseModel):
    message: str


ALLOWED_SENIORITY = frozenset({"junior", "mid", "senior", "staff", "lead"})
ALLOWED_REMOTE_POLICY = frozenset({"remote_friendly", "hybrid", "onsite"})


class JdPolishRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    seniority: str = Field(default="senior", max_length=50)
    remote_policy: str = Field(default="remote_friendly", max_length=50)
    must_have: List[str] = Field(default_factory=list)
    nice_to_have: List[str] = Field(default_factory=list)
    company_notes: Optional[str] = Field(default=None, max_length=2000)
    draft_description: Optional[str] = None
    draft_requirements: Optional[List[str]] = None

    @field_validator("seniority")
    @classmethod
    def seniority_ok(cls, v: str) -> str:
        s = v.strip().lower()
        if s not in ALLOWED_SENIORITY:
            raise ValueError(
                f"seniority must be one of: {', '.join(sorted(ALLOWED_SENIORITY))}"
            )
        return s

    @field_validator("remote_policy")
    @classmethod
    def remote_ok(cls, v: str) -> str:
        s = v.strip().lower()
        if s not in ALLOWED_REMOTE_POLICY:
            raise ValueError(
                f"remote_policy must be one of: {', '.join(sorted(ALLOWED_REMOTE_POLICY))}"
            )
        return s


class JdPolishResponse(BaseModel):
    title: str
    description: str
    requirements: List[str]


class AnalyticsMetrics(BaseModel):
    total_applicants: int
    screened_count: int
    avg_screening_ms: Optional[float] = None
    screening_reject_pct: Optional[float] = None
    avg_jd_bias_score: Optional[float] = None


class AnalyticsCandidateRow(BaseModel):
    candidate_id: str
    name: str
    status: str
    score: Optional[float] = None
    decision: Optional[str] = None
    reasoning: Optional[str] = None
    skill_match: Optional[float] = None
    experience_match: Optional[float] = None
    project_match: Optional[float] = None
    semantic_match: Optional[float] = None


class AnalyticsSkillGap(BaseModel):
    skill: str
    count: int


class AnalyticsDashboardResponse(BaseModel):
    job_id: str
    metrics: AnalyticsMetrics
    manual_hours_per_candidate: float
    hours_saved_estimate: float
    pipeline_status_counts: Dict[str, int]
    candidates: List[AnalyticsCandidateRow]
    top_skill_gaps: List[AnalyticsSkillGap]


# -----------------
# Endpoints
# -----------------

@router.get("/api")
async def api_overview():
    """Machine-readable API overview (UI is served at `/` when static files are mounted)."""
    return {
        "name": "AI Hiring Assistant API",
        "version": "1.0.0",
        "docs": "/docs",
        "ui": "/",
        "endpoints": [
            {"method": "GET",  "path": "/api",               "description": "This overview JSON"},
            {"method": "GET",  "path": "/health",            "description": "Health check"},
            {"method": "POST", "path": "/run",               "description": "Chat with the AI hiring assistant"},
            {"method": "GET",  "path": "/jobs",              "description": "List all jobs (text)"},
            {"method": "POST", "path": "/jobs",             "description": "Create job (JD builder / API)"},
            {"method": "GET",  "path": "/jobs/data",        "description": "List jobs as JSON for forms"},
            {"method": "GET",  "path": "/jobs/{job_id}",   "description": "Get one job (full JD JSON)"},
            {"method": "DELETE", "path": "/jobs/{job_id}", "description": "Delete job (candidates job_id set null)"},
            {"method": "PATCH", "path": "/jobs/{job_id}",   "description": "Update job (e.g. status open/closed)"},
            {"method": "POST", "path": "/jd/polish",        "description": "AI-polish JD from spec + optional draft"},
            {"method": "POST", "path": "/candidates",       "description": "Create candidate (validated)"},
            {
                "method": "GET",
                "path": "/candidates/{candidate_id}",
                "description": "Get candidate (JSON for UI; optional screening breakdown for linked job)",
            },
            {"method": "PATCH", "path": "/candidates/{candidate_id}", "description": "Update candidate fields (resume_text triggers embedding reindex)"},
            {"method": "POST", "path": "/candidates/{candidate_id}/resume/reindex", "description": "Re-chunk and embed resume for vector search"},
            {"method": "POST", "path": "/candidates/{candidate_id}/resume/pdf", "description": "Upload local PDF; extract text to resume_text + reindex"},
            {"method": "DELETE", "path": "/candidates/{candidate_id}", "description": "Delete candidate (cascades comms/logs)"},
            {"method": "GET", "path": "/jobs/{job_id}/screening/rank", "description": "Screening shortlist JSON for a job"},
            {"method": "GET",  "path": "/pipeline",          "description": "View the hiring pipeline"},
            {"method": "GET",  "path": "/pipeline/data",    "description": "Pipeline JSON with screening scores for UI"},
            {"method": "GET",  "path": "/analytics/dashboard", "description": "Analytics metrics, donut data, candidates + reasoning"},
            {"method": "GET",  "path": "/candidate/{id}",    "description": "Get candidate details"},
        ]
    }


@router.get("/health")
async def health_check():
    """Simple health check endpoint."""
    return {"status": "healthy"}


@router.post("/run", response_model=RunResponse)
async def run_agent(req: RunRequest):
    """
    Main endpoint to interact with the Primary Agent.
    Maintains conversional state via the session_id.
    """
    # Import from main locally to avoid circular dependencies
    from hiring_assistant.main import runner

    if not runner:
        raise HTTPException(status_code=500, detail="ADK Runner not initialized.")

    # Wrap incoming message
    content = types.Content(role='user', parts=[types.Part.from_text(text=req.message)])

    # Ensure session exists or create it
    try:
        session = await runner.session_service.get_session(
            app_name=runner.app_name,
            user_id=req.user_id,
            session_id=req.session_id
        )
        if not session:
            await runner.session_service.create_session(
                app_name=runner.app_name,
                user_id=req.user_id,
                session_id=req.session_id
            )
    except Exception as e:
        logger.warning(f"Could not explicitly check/create session: {e}")

    agent_response = ""
    last_tool_output = ""
    try:
        async for event in runner.run_async(
            user_id=req.user_id,
            session_id=req.session_id,
            new_message=content
        ):
            logger.debug(f"Event type={type(event).__name__}, author={getattr(event, 'author', '?')}")

            lt, ltool = _extract_reply_from_adk_event(event)
            if lt:
                agent_response = lt
            if ltool:
                last_tool_output = ltool

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

    if last_tool_output and _is_placeholder_assistant_text(agent_response):
        agent_response = last_tool_output
    elif not agent_response.strip() and last_tool_output:
        agent_response = last_tool_output

    # Last resort: pull from the session history
    if not agent_response.strip() or _is_placeholder_assistant_text(agent_response):
        try:
            session = await runner.session_service.get_session(
                app_name=runner.app_name,
                user_id=req.user_id,
                session_id=req.session_id
            )
            if session and session.events:
                # Walk backwards to find the last assistant message (text or tool result)
                for ev in reversed(session.events):
                    author = getattr(ev, "author", "")
                    if author == "user":
                        continue
                    picked_text, picked_tool = _extract_reply_from_adk_event(ev)
                    if picked_text and not _is_placeholder_assistant_text(picked_text):
                        agent_response = picked_text
                        break
                    if picked_tool:
                        agent_response = picked_tool
                        break
                    if picked_text:
                        agent_response = picked_text
                        break
        except Exception as e:
            logger.warning(f"Could not retrieve session history: {e}")

    if not agent_response.strip() or _is_placeholder_assistant_text(agent_response):
        fb = await _try_fallback_tool_response(req.message)
        if fb:
            agent_response = fb

    if not agent_response.strip() or _is_placeholder_assistant_text(agent_response):
        agent_response = "The agent completed the action but did not return a textual response."

    return RunResponse(
        response=agent_response,
        session_id=req.session_id
    )


@router.get("/pipeline")
async def get_hiring_pipeline(job_id: Optional[str] = None):
    """
    Returns the current hiring pipeline, either globally or filtered by job.
    """
    try:
        result = await get_pipeline(job_id)
        return {"pipeline": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/pipeline/data")
async def get_hiring_pipeline_data(job_id: Optional[str] = None):
    """Structured pipeline rows for the web UI (includes screening score when available)."""
    try:
        candidates = await get_pipeline_rows(job_id)
        return {"candidates": candidates}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/analytics/dashboard", response_model=AnalyticsDashboardResponse)
async def get_analytics_dashboard(job_id: Optional[str] = None):
    """
    Aggregated analytics for the dashboard UI (job filter or all assigned candidates).
    Query: job_id=UUID or job_id=all or omit for all.
    """
    raw = (job_id or "").strip() or None
    if raw and raw.lower() != "all":
        try:
            UUID(raw)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid job_id. Use a UUID or 'all'.")
        rec = await get_job_record(raw)
        if not rec:
            raise HTTPException(status_code=404, detail="Job not found.")
    try:
        data = await fetch_analytics_dashboard(raw)
        return AnalyticsDashboardResponse(
            job_id=str(data["job_id"]),
            metrics=AnalyticsMetrics(**data["metrics"]),
            manual_hours_per_candidate=float(data["manual_hours_per_candidate"]),
            hours_saved_estimate=float(data["hours_saved_estimate"]),
            pipeline_status_counts=data["pipeline_status_counts"],
            candidates=[AnalyticsCandidateRow(**c) for c in data["candidates"]],
            top_skill_gaps=[AnalyticsSkillGap(**g) for g in data["top_skill_gaps"]],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("analytics dashboard failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/jobs")
async def get_all_jobs(status: Optional[str] = None):
    """
    Lists jobs from the database.
    """
    try:
        result = await list_jobs(status)
        return {"jobs": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/jobs/data")
async def get_jobs_data(status: Optional[str] = None):
    """Structured job list for dropdowns and forms."""
    try:
        jobs = await list_jobs_records(status)
        return {"jobs": jobs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/activity")
async def get_activity_feed():
    """Returns a unified activity feed across candidates, interviews, and communications."""
    from hiring_assistant.db.connection import get_db_pool
    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT 
                    'candidate_applied' as type,
                    c.name as subtitle,
                    'Applied for ' || COALESCE(j.title, 'Job') as main_text,
                    c.created_at as time
                FROM candidates c
                LEFT JOIN jobs j ON c.job_id = j.job_id
                
                UNION ALL
                
                SELECT
                    'email_sent' as type,
                    c.name as subtitle,
                    'Sent email: ' || comm.type as main_text,
                    comm.sent_at as time
                FROM communications comm
                JOIN candidates c ON comm.candidate_id = c.candidate_id
                
                UNION ALL
                
                SELECT
                    'interview_scheduled' as type,
                    c.name as subtitle,
                    'Interview scheduled' as main_text,
                    il.created_at as time
                FROM interview_logs il
                JOIN candidates c ON il.candidate_id = c.candidate_id
                
                ORDER BY time DESC
                LIMIT 15
                """
            )
            
            activity = []
            for r in rows:
                activity.append({
                    "type": r["type"],
                    "subtitle": r["subtitle"],
                    "main_text": r["main_text"],
                    "time": r["time"].isoformat() if r["time"] else None
                })
            
            return {"activity": activity}
    except Exception as e:
        logger.exception("Failed to fetch activity feed")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/jobs", response_model=CreateJobResponse)
async def post_create_job(req: CreateJobRequest):
    """Persist a new job (explicit save from JD Builder or integrations)."""
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Title is required.")
    desc = req.description if req.description is not None else ""
    reqs = [str(r).strip() for r in (req.requirements or []) if str(r).strip()]
    try:
        data = await create_job_record(title, desc, reqs)
    except Exception as e:
        logger.exception("create_job_record failed")
        raise HTTPException(status_code=500, detail=str(e)) from e
    job_id = data["job_id"]
    flags = [JobBiasFlag(**f) for f in (data.get("bias_flags") or [])]
    return CreateJobResponse(
        message=f"Successfully created job '{title}'.",
        job_id=job_id,
        bias_detected=bool(data.get("bias_detected")),
        bias_score=int(data.get("bias_score") or 0),
        bias_flags=flags,
        bias_summary=str(data.get("bias_summary") or ""),
    )


@router.post("/jd/polish", response_model=JdPolishResponse)
async def post_jd_polish(req: JdPolishRequest):
    """Refine JD text with Gemini (JSON). Does not write to the database."""
    try:
        out: JdPolishOutput = await polish_jd(
            title=req.title.strip(),
            seniority=req.seniority,
            remote_policy=req.remote_policy,
            must_have=[str(x).strip() for x in req.must_have if str(x).strip()],
            nice_to_have=[str(x).strip() for x in req.nice_to_have if str(x).strip()],
            company_notes=req.company_notes,
            draft_description=req.draft_description,
            draft_requirements=req.draft_requirements,
        )
    except ValueError as e:
        msg = str(e)
        if "GOOGLE_API_KEY" in msg:
            raise HTTPException(status_code=503, detail=msg) from e
        raise HTTPException(status_code=502, detail=msg) from e
    except Exception as e:
        logger.exception("jd/polish failed")
        raise HTTPException(status_code=502, detail=str(e)) from e

    return JdPolishResponse(
        title=out.title.strip(),
        description=out.description,
        requirements=out.requirements,
    )


@router.get("/jobs/{job_id}", response_model=JobDetailResponse)
async def get_job_detail(job_id: UUID):
    """Full job posting for UI / integrations."""
    try:
        rec = await get_job_record(str(job_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JobDetailResponse(**rec)


@router.delete("/jobs/{job_id}", response_model=DeleteJobResponse)
async def delete_job_endpoint(job_id: UUID):
    """Remove job; candidates linked with this job_id are set to NULL (FK)."""
    try:
        deleted = await delete_job_record(str(job_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not deleted:
        raise HTTPException(status_code=404, detail="Job not found.")
    return DeleteJobResponse(message="Job deleted.")


@router.patch("/jobs/{job_id}", response_model=PatchJobResponse)
async def patch_job(job_id: UUID, body: PatchJobRequest):
    """Set job status (open, closed, draft, paused)."""
    try:
        result = await update_job(str(job_id), status=body.status)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if result.startswith("Error:"):
        raise HTTPException(status_code=404, detail=result)
    return PatchJobResponse(message=result)


@router.post("/candidates", response_model=CreateCandidateResponse)
async def create_candidate(
    req: CreateCandidateRequest,
    background_tasks: BackgroundTasks,
):
    """Create a candidate with email domain and phone validation."""
    name_clean = req.name.strip()
    if not name_clean:
        raise HTTPException(status_code=422, detail="Name is required.")

    try:
        email_norm = validate_candidate_email(
            req.email, settings.candidate_email_allowed_domains_set
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    raw_phone = normalize_phone_optional(req.phone)
    try:
        validate_phone_normalized(raw_phone)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    phone_store = normalize_phone_for_storage(raw_phone)

    try:
        cid = await insert_candidate_record(
            name_clean, email_norm, phone_store, req.job_id
        )
    except ValueError as e:
        if str(e) == "candidate_already_exists":
            raise HTTPException(
                status_code=400, detail="Candidate already exists."
            ) from e
        raise HTTPException(
            status_code=400, detail="Invalid job_id: no matching job."
        ) from None

    background_tasks.add_task(
        screen_candidate_apply_background,
        str(cid),
        str(req.job_id),
    )

    return CreateCandidateResponse(
        message=f"Successfully added candidate '{name_clean}'.",
        candidate_id=str(cid),
    )


@router.delete("/candidates/{candidate_id}", response_model=DeleteCandidateResponse)
async def delete_candidate_endpoint(candidate_id: UUID):
    """Remove candidate; communications and interview_logs cascade."""
    try:
        deleted = await delete_candidate_record(str(candidate_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not deleted:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    return DeleteCandidateResponse(message="Candidate deleted.")


@router.get("/candidates/{candidate_id}", response_model=CandidateDetailResponse)
async def get_candidate_json(candidate_id: UUID):
    """Structured candidate profile for the pipeline UI."""
    try:
        rec = await get_candidate_record(str(candidate_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not rec:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    return CandidateDetailResponse(**rec)


@router.get("/jobs/{job_id}/screening/rank")
async def get_job_screening_rank(job_id: UUID, top_n: int = 10):
    """Ordered screening results for a job (requires migration 002 + prior screening runs)."""
    n = max(1, min(top_n, 100))
    try:
        rows = await rank_screenings_for_job(str(job_id), top_n=n)
    except Exception as e:
        logger.exception("screening rank failed")
        raise HTTPException(status_code=500, detail=str(e)) from e
    return {"job_id": str(job_id), "top_n": n, "rankings": rows}


@router.post("/candidates/{candidate_id}/resume/reindex")
async def post_resume_reindex(candidate_id: UUID, background_tasks: BackgroundTasks):
    """Queue async re-chunk + embed of resume_text/notes into pgvector."""
    rec = await get_candidate_record(str(candidate_id))
    if not rec:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    background_tasks.add_task(reindex_candidate_resume, str(candidate_id))
    return {"message": "Resume reindex queued.", "candidate_id": str(candidate_id)}


@router.post("/candidates/{candidate_id}/resume/pdf", response_model=UploadResumePdfResponse)
async def post_candidate_resume_pdf(
    candidate_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Resume PDF from your computer"),
):
    """
    Accept a local PDF, extract text server-side (pypdf), save to ``resume_text``,
    and queue pgvector reindex. Max size from settings (default 5 MiB).
    """
    exists = await get_candidate_record(str(candidate_id))
    if not exists:
        raise HTTPException(status_code=404, detail="Candidate not found.")

    raw = await file.read()
    max_b = settings.resume_pdf_max_bytes
    if len(raw) > max_b:
        mib = max(max_b // (1024 * 1024), 1)
        raise HTTPException(
            status_code=413,
            detail=f"PDF too large (max ~{mib} MiB).",
        )
    if not raw.startswith(b"%PDF"):
        raise HTTPException(
            status_code=400,
            detail="File does not look like a PDF (missing %PDF header).",
        )

    ct = (file.content_type or "").lower().split(";")[0].strip()
    if ct.startswith("image/") or ct in ("text/html", "text/plain"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a PDF file, not an image or HTML page.",
        )

    try:
        text = extract_text_from_pdf_bytes(raw)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    try:
        rec = await patch_candidate_record(str(candidate_id), {"resume_text": text})
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        logger.exception("patch after PDF extract failed")
        raise HTTPException(status_code=500, detail=str(e)) from e

    if not rec:
        raise HTTPException(status_code=404, detail="Candidate not found.")

    background_tasks.add_task(reindex_candidate_resume, str(candidate_id))
    jid = rec.get("job_id")
    if jid:
        background_tasks.add_task(
            screen_candidate_apply_background,
            str(candidate_id),
            str(jid),
            force_refresh=True,
        )
    return UploadResumePdfResponse(
        message="Resume text extracted from PDF and saved. Vector reindex queued.",
        extracted_chars=len(text),
        candidate=CandidateDetailResponse(**rec),
    )


@router.patch("/candidates/{candidate_id}", response_model=CandidateDetailResponse)
async def patch_candidate_endpoint(
    candidate_id: UUID,
    body: PatchCandidateRequest,
    background_tasks: BackgroundTasks,
):
    """Update name, email, phone, status, notes, resume_text, or job link (no templated status emails)."""
    payload = body.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=422, detail="No fields to update.")
    try:
        rec = await patch_candidate_record(str(candidate_id), payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not rec:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    if "resume_text" in payload:
        background_tasks.add_task(reindex_candidate_resume, str(candidate_id))
        jid = rec.get("job_id")
        if jid:
            background_tasks.add_task(
                screen_candidate_apply_background,
                str(candidate_id),
                str(jid),
                force_refresh=True,
            )
    return CandidateDetailResponse(**rec)


@router.get("/candidate/{candidate_id}")
async def get_candidate_details(candidate_id: str):
    """
    Gets full details for a specific candidate.
    """
    try:
        result = await get_candidate(candidate_id)
        return {"candidate": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
