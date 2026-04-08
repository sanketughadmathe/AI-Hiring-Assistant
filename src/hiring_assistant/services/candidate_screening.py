"""
Gemini extracts structured screening signals; Python computes score, decision, and DB upsert.
Uses pgvector retrieval snippets when available.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import time
from typing import Any, Optional

import asyncpg
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from hiring_assistant.config import settings
from hiring_assistant.db.connection import get_db_pool
from hiring_assistant.services.resume_embeddings import (
    embed_query_text,
    reindex_candidate_resume,
    retrieve_top_chunks,
    semantic_match_from_similarities,
)
from hiring_assistant.tools.candidate_tools import update_status
from hiring_assistant.tools.job_tools import get_job_record

logger = logging.getLogger(__name__)

SCREENING_MODEL = "gemini-2.5-flash"

# Deterministic blend (plan): skill, experience, project, semantic
W_SKILL = 0.40
W_EXPERIENCE = 0.25
W_PROJECT = 0.15
W_SEMANTIC = 0.20


class ScreeningSignals(BaseModel):
    """LLM output only — no score or decision."""

    skill_match: float = Field(..., ge=0.0, le=1.0)
    experience_match: float = Field(..., ge=0.0, le=1.0)
    project_match: float = Field(..., ge=0.0, le=1.0)
    strengths: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    reasoning: str = Field(default="")


def decision_from_score(score: float) -> str:
    if score >= 75.0:
        return "SHORTLIST"
    if score >= 50.0:
        return "MAYBE"
    return "REJECT"


def map_screening_decision_to_pipeline_status(decision: str) -> str | None:
    """Map SHORTLIST/MAYBE/REJECT to candidates.status; unknown returns None."""
    d = (decision or "").strip().upper()
    if d == "SHORTLIST":
        return "Interview"
    if d == "MAYBE":
        return "Screening"
    if d == "REJECT":
        return "Rejected"
    return None


def should_skip_pipeline_autoupdate_for_current_status(current: str | None) -> bool:
    """Do not auto-change pipeline once candidate is past early stages."""
    if not current:
        return True
    return current in ("Interview", "Offer", "Hired")


async def apply_screening_decision_to_pipeline(
    candidate_id: str,
    screening_decision: str,
) -> str | None:
    """
    Optionally sync pipeline status + send templated email via update_status.
    Returns a short note for chat/UI, or None when nothing to report.
    """
    if not settings.screening_auto_pipeline_update:
        return None
    target = map_screening_decision_to_pipeline_status(screening_decision)
    if not target:
        return None

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT status FROM candidates WHERE candidate_id = $1::uuid",
            candidate_id,
        )
    if not row:
        return None
    current = row["status"] or ""

    if should_skip_pipeline_autoupdate_for_current_status(current):
        return (
            f"Pipeline status unchanged ({current}); screening saved. "
            "Auto-updates apply only before Interview/Offer/Hired."
        )
    if current == target:
        return None

    try:
        return await update_status(candidate_id, target, notify_candidate=True)
    except Exception as e:
        logger.exception("apply_screening_decision_to_pipeline: update_status failed")
        return f"Screening saved; pipeline update failed: {e}"


def final_score_from_components(
    skill_match: float,
    experience_match: float,
    project_match: float,
    semantic_match: float,
) -> float:
    raw = (
        skill_match * W_SKILL
        + experience_match * W_EXPERIENCE
        + project_match * W_PROJECT
        + semantic_match * W_SEMANTIC
    )
    return round(100.0 * raw, 1)


def build_job_query_text(job: dict[str, Any]) -> str:
    parts = [
        f"Title: {job.get('title') or ''}",
        f"Description:\n{job.get('description') or ''}",
    ]
    reqs = job.get("requirements") or []
    if reqs:
        parts.append("Requirements:\n- " + "\n- ".join(str(r) for r in reqs))
    return "\n\n".join(parts).strip()


async def list_candidate_ids_for_job(job_id: str) -> list[str]:
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT candidate_id FROM candidates
            WHERE job_id = $1::uuid
            ORDER BY created_at ASC
            """,
            job_id,
        )
    return [str(r["candidate_id"]) for r in rows]


async def get_cached_screening(candidate_id: str, job_id: str) -> Optional[dict[str, Any]]:
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            try:
                row = await conn.fetchrow(
                    """
                    SELECT screening_id, candidate_id, job_id, score, skill_match,
                           experience_match, project_match, semantic_match, decision,
                           strengths, missing_skills, risk_flags, reasoning,
                           retrieved_snippets, created_at, updated_at,
                           screening_duration_ms
                    FROM candidate_screenings
                    WHERE candidate_id = $1::uuid AND job_id = $2::uuid
                    """,
                    candidate_id,
                    job_id,
                )
            except asyncpg.exceptions.UndefinedColumnError:
                row = await conn.fetchrow(
                    """
                    SELECT screening_id, candidate_id, job_id, score, skill_match,
                           experience_match, project_match, semantic_match, decision,
                           strengths, missing_skills, risk_flags, reasoning,
                           retrieved_snippets, created_at, updated_at
                    FROM candidate_screenings
                    WHERE candidate_id = $1::uuid AND job_id = $2::uuid
                    """,
                    candidate_id,
                    job_id,
                )
        except asyncpg.exceptions.UndefinedTableError:
            return None
    if not row:
        return None
    return _screening_row_to_dict(row)


def screening_detail_for_api(full: dict[str, Any]) -> dict[str, Any]:
    """Subset of a screening row + score weights for GET /candidates JSON (no snippets)."""
    return {
        "score": float(full["score"]),
        "decision": str(full["decision"]),
        "skill_match": float(full["skill_match"]),
        "experience_match": float(full["experience_match"]),
        "project_match": float(full["project_match"]),
        "semantic_match": float(full["semantic_match"]),
        "reasoning": (full.get("reasoning") or "") or "",
        "strengths": list(full.get("strengths") or []),
        "missing_skills": list(full.get("missing_skills") or []),
        "risk_flags": list(full.get("risk_flags") or []),
        "updated_at": full.get("updated_at"),
        "score_weights": {
            "skill_match": W_SKILL,
            "experience_match": W_EXPERIENCE,
            "project_match": W_PROJECT,
            "semantic_match": W_SEMANTIC,
        },
    }


def _screening_row_to_dict(row: Any) -> dict[str, Any]:
    def jlist(col: Any) -> list[Any]:
        if col is None:
            return []
        if isinstance(col, list):
            return col
        if isinstance(col, str):
            try:
                return json.loads(col)
            except json.JSONDecodeError:
                return []
        return list(col) if col else []

    return {
        "screening_id": str(row["screening_id"]),
        "candidate_id": str(row["candidate_id"]),
        "job_id": str(row["job_id"]),
        "score": float(row["score"]),
        "skill_match": float(row["skill_match"]),
        "experience_match": float(row["experience_match"]),
        "project_match": float(row["project_match"]),
        "semantic_match": float(row["semantic_match"]),
        "decision": row["decision"],
        "strengths": jlist(row["strengths"]),
        "missing_skills": jlist(row["missing_skills"]),
        "risk_flags": jlist(row["risk_flags"]),
        "reasoning": row["reasoning"] or "",
        "retrieved_snippets": row["retrieved_snippets"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "screening_duration_ms": _row_screening_duration_ms(row),
    }


def _row_screening_duration_ms(row: Any) -> Optional[int]:
    try:
        v = row["screening_duration_ms"]
    except (KeyError, IndexError):
        return None
    if v is None:
        return None
    return int(v)


def format_screening_summary(d: dict[str, Any], *, candidate_name: str = "") -> str:
    header = f"Screening for {candidate_name or d['candidate_id']}"
    lines = [
        header,
        f"Job ID: {d['job_id']}",
        f"Score: {d['score']} | Decision: {d['decision']}",
        f"Matches — skill: {d['skill_match']}, experience: {d['experience_match']}, "
        f"project: {d['project_match']}, semantic: {d['semantic_match']}",
        f"Strengths: {', '.join(d['strengths']) or '(none)'}",
        f"Missing skills: {', '.join(d['missing_skills']) or '(none)'}",
        f"Risk flags: {', '.join(d['risk_flags']) or '(none)'}",
        f"Reasoning: {d['reasoning']}",
    ]
    note = d.get("pipeline_update_note")
    if note:
        lines.append(f"Pipeline / notifications: {note}")
    return "\n".join(lines)


async def _fetch_candidate_row(candidate_id: str) -> Optional[dict[str, Any]]:
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                SELECT candidate_id, name, job_id, resume_text, notes
                FROM candidates
                WHERE candidate_id = $1::uuid
                """,
                candidate_id,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            row = await conn.fetchrow(
                """
                SELECT candidate_id, name, job_id, notes
                FROM candidates
                WHERE candidate_id = $1::uuid
                """,
                candidate_id,
            )
    if not row:
        return None
    d = dict(row)
    if "resume_text" not in d:
        d["resume_text"] = None
    return d


async def _upsert_screening(
    candidate_id: str,
    job_id: str,
    *,
    score: float,
    skill_match: float,
    experience_match: float,
    project_match: float,
    semantic_match: float,
    decision: str,
    strengths: list[str],
    missing_skills: list[str],
    risk_flags: list[str],
    reasoning: str,
    retrieved_snippets: Optional[list[dict[str, Any]]],
    screening_duration_ms: Optional[int] = None,
) -> dict[str, Any]:
    pool = await get_db_pool()
    snippets_json = json.dumps(retrieved_snippets) if retrieved_snippets is not None else None
    args_base = (
        candidate_id,
        job_id,
        score,
        skill_match,
        experience_match,
        project_match,
        semantic_match,
        decision,
        json.dumps(strengths),
        json.dumps(missing_skills),
        json.dumps(risk_flags),
        reasoning,
        snippets_json,
    )
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO candidate_screenings (
                    candidate_id, job_id, score, skill_match, experience_match, project_match,
                    semantic_match, decision, strengths, missing_skills, risk_flags, reasoning,
                    retrieved_snippets, screening_duration_ms
                ) VALUES (
                    $1::uuid, $2::uuid, $3, $4, $5, $6, $7, $8,
                    $9::jsonb, $10::jsonb, $11::jsonb, $12, $13::jsonb, $14
                )
                ON CONFLICT (candidate_id, job_id) DO UPDATE SET
                    score = EXCLUDED.score,
                    skill_match = EXCLUDED.skill_match,
                    experience_match = EXCLUDED.experience_match,
                    project_match = EXCLUDED.project_match,
                    semantic_match = EXCLUDED.semantic_match,
                    decision = EXCLUDED.decision,
                    strengths = EXCLUDED.strengths,
                    missing_skills = EXCLUDED.missing_skills,
                    risk_flags = EXCLUDED.risk_flags,
                    reasoning = EXCLUDED.reasoning,
                    retrieved_snippets = EXCLUDED.retrieved_snippets,
                    screening_duration_ms = EXCLUDED.screening_duration_ms,
                    updated_at = NOW()
                RETURNING screening_id, candidate_id, job_id, score, skill_match,
                          experience_match, project_match, semantic_match, decision,
                          strengths, missing_skills, risk_flags, reasoning,
                          retrieved_snippets, created_at, updated_at,
                          screening_duration_ms
                """,
                *args_base,
                screening_duration_ms,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            row = await conn.fetchrow(
                """
                INSERT INTO candidate_screenings (
                    candidate_id, job_id, score, skill_match, experience_match, project_match,
                    semantic_match, decision, strengths, missing_skills, risk_flags, reasoning,
                    retrieved_snippets
                ) VALUES (
                    $1::uuid, $2::uuid, $3, $4, $5, $6, $7, $8,
                    $9::jsonb, $10::jsonb, $11::jsonb, $12, $13::jsonb
                )
                ON CONFLICT (candidate_id, job_id) DO UPDATE SET
                    score = EXCLUDED.score,
                    skill_match = EXCLUDED.skill_match,
                    experience_match = EXCLUDED.experience_match,
                    project_match = EXCLUDED.project_match,
                    semantic_match = EXCLUDED.semantic_match,
                    decision = EXCLUDED.decision,
                    strengths = EXCLUDED.strengths,
                    missing_skills = EXCLUDED.missing_skills,
                    risk_flags = EXCLUDED.risk_flags,
                    reasoning = EXCLUDED.reasoning,
                    retrieved_snippets = EXCLUDED.retrieved_snippets,
                    updated_at = NOW()
                RETURNING screening_id, candidate_id, job_id, score, skill_match,
                          experience_match, project_match, semantic_match, decision,
                          strengths, missing_skills, risk_flags, reasoning,
                          retrieved_snippets, created_at, updated_at
                """,
                *args_base,
            )
    if not row:
        raise RuntimeError("Upsert screening returned no row.")
    return _screening_row_to_dict(row)


async def _update_screening_duration_ms(
    candidate_id: str, job_id: str, duration_ms: int
) -> None:
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            await conn.execute(
                """
                UPDATE candidate_screenings
                SET screening_duration_ms = $3
                WHERE candidate_id = $1::uuid AND job_id = $2::uuid
                """,
                candidate_id,
                job_id,
                duration_ms,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            logger.warning(
                "screening_duration_ms missing; apply migration 004_screening_duration_ms.sql"
            )


async def _extract_signals_with_gemini(
    *,
    job_text: str,
    resume_text: str,
    retrieved_excerpts: list[tuple[str, float]],
    candidate_name: str,
) -> ScreeningSignals:
    key = (settings.google_api_key or "").strip()
    # On Google Cloud, genai.Client can use the service account if api_key is None.

    excerpt_lines: list[str] = []
    for i, (chunk, sim) in enumerate(retrieved_excerpts, start=1):
        excerpt_lines.append(f"[{i}] (similarity {sim:.3f}) {chunk[:800]}")

    now = dt.datetime.now()
    current_date_str = now.strftime("%d %B %Y")

    user_prompt = "\n".join(
        [
            "You evaluate a candidate against ONE job. Output JSON only per schema.",
            f"Current Date: {current_date_str}",
            "Do not invent skills or employers not supported by the resume text.",
            "If evidence is thin, score conservatively and say so in reasoning.",
            "IMPORTANT: Use the Current Date specifically to calculate years of experience correctly and to distinguish current from past or future roles.",
            "",
            "--- Job ---",
            job_text,
            "",
            "--- Candidate name ---",
            candidate_name,
            "",
            "--- Full resume / profile text ---",
            resume_text[:12000] if resume_text else "(empty)",
            "",
            "--- Semantically aligned resume excerpts (vector search) ---",
            "\n".join(excerpt_lines) if excerpt_lines else "(none — no index or empty resume)",
            "",
            "Return subscores 0–1: skill_match, experience_match, project_match.",
            "Lists: strengths, missing_skills, risk_flags (short strings).",
            "reasoning: brief recruiter-facing summary.",
        ]
    )

    # If key is empty, Client attempts to use Vertex AI settings + ADC.
    client = genai.Client(
        api_key=key or None,
        project=settings.gcp_project_id or None,
        location=settings.gcp_region or None,
    )
    config = types.GenerateContentConfig(
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=ScreeningSignals,
    )
    try:
        resp = await client.aio.models.generate_content(
            model=SCREENING_MODEL,
            contents=user_prompt,
            config=config,
        )
    except Exception as e:
        logger.exception("Screening Gemini call failed")
        raise ValueError(f"Model request failed: {e}") from e

    parsed = getattr(resp, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, ScreeningSignals):
            return parsed
        if isinstance(parsed, dict):
            return ScreeningSignals.model_validate(parsed)

    text = (getattr(resp, "text", None) or "").strip()
    if not text:
        raise ValueError("Model returned empty screening response.")
    data = json.loads(text)
    return ScreeningSignals.model_validate(data)


async def run_screening(
    candidate_id: str,
    job_id: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Run screening pipeline and return a screening dict (from DB after upsert).
    """
    if not force_refresh:
        cached = await get_cached_screening(candidate_id, job_id)
        if cached:
            return cached

    job = await get_job_record(job_id)
    if not job:
        raise ValueError(f"Job not found: {job_id}")

    t0 = time.perf_counter()

    cand = await _fetch_candidate_row(candidate_id)
    if not cand:
        raise ValueError(f"Candidate not found: {candidate_id}")

    resume_body = (cand.get("resume_text") or "").strip() or (cand.get("notes") or "").strip()
    limited_evidence = not resume_body

    job_text = build_job_query_text(job)
    retrieved: list[tuple[str, float]] = []
    semantic_match = 0.0
    snippets: list[dict[str, Any]] = []

    if resume_body:
        try:
            await reindex_candidate_resume(candidate_id)
        except Exception as e:
            logger.warning("reindex_candidate_resume skipped/failed: %s", e)

        try:
            q_emb = await embed_query_text(job_text)
            k = max(1, settings.screening_retrieval_top_k)
            retrieved = await retrieve_top_chunks(candidate_id, q_emb, k)
            sims = [s for _, s in retrieved]
            semantic_match = semantic_match_from_similarities(sims)
            snippets = [
                {"text": t[:500], "similarity": round(s, 4)} for t, s in retrieved
            ]
        except ValueError as e:
            logger.warning("Embedding / retrieval skipped: %s", e)
        except Exception as e:
            logger.warning("Retrieval failed: %s", e)

    resume_for_prompt = resume_body if resume_body else "(No resume_text or notes — limited evidence.)"
    if limited_evidence:
        resume_for_prompt += "\n\n[WARN] Insufficient profile text for strong evaluation."

    signals = await _extract_signals_with_gemini(
        job_text=job_text,
        resume_text=resume_for_prompt,
        retrieved_excerpts=retrieved,
        candidate_name=str(cand.get("name") or ""),
    )

    final_score = final_score_from_components(
        signals.skill_match,
        signals.experience_match,
        signals.project_match,
        semantic_match,
    )
    decision = decision_from_score(final_score)

    try:
        result = await _upsert_screening(
            candidate_id,
            job_id,
            score=final_score,
            skill_match=signals.skill_match,
            experience_match=signals.experience_match,
            project_match=signals.project_match,
            semantic_match=semantic_match,
            decision=decision,
            strengths=signals.strengths,
            missing_skills=signals.missing_skills,
            risk_flags=signals.risk_flags,
            reasoning=signals.reasoning,
            retrieved_snippets=snippets or None,
            screening_duration_ms=None,
        )
    except asyncpg.exceptions.UndefinedTableError as e:
        raise ValueError(
            "Screening tables missing. Apply migrations 002_resume_screening.sql (and 003_pgvector_resume_chunks.sql for vector search)."
        ) from e

    # Do not move pipeline or send mail on thin evidence (e.g. POST /candidates before PDF
    # finishes); a second run with resume would otherwise send rejection then interview/screening.
    pipeline_note: str | None = None
    if limited_evidence:
        pipeline_note = (
            "Pipeline and candidate email unchanged: no resume or notes yet; "
            "screening row saved. A full run after resume upload will update status when enabled."
        )
    else:
        pipeline_note = await apply_screening_decision_to_pipeline(candidate_id, decision)

    duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
    await _update_screening_duration_ms(candidate_id, job_id, duration_ms)
    result = {
        **result,
        "screening_duration_ms": duration_ms,
    }

    if pipeline_note:
        result = {**result, "pipeline_update_note": pipeline_note}
    return result


async def screen_candidate_apply_background(
    candidate_id: str,
    job_id: str,
    *,
    force_refresh: bool = False,
) -> None:
    """
    Best-effort screening after apply or resume update (HTTP BackgroundTasks or asyncio.create_task).
    Respects screening_on_candidate_apply; logs and swallows errors.
    """
    if not settings.screening_on_candidate_apply:
        return
    try:
        await run_screening(candidate_id, job_id, force_refresh=force_refresh)
    except Exception:
        logger.exception(
            "screen_candidate_apply_background failed candidate_id=%s job_id=%s",
            candidate_id,
            job_id,
        )


async def rank_screenings_for_job(job_id: str, top_n: int = 10) -> list[dict[str, Any]]:
    pool = await get_db_pool()
    limit = max(1, min(top_n, 100))
    async with pool.acquire() as conn:
        try:
            try:
                rows = await conn.fetch(
                    """
                    SELECT cs.screening_id, cs.candidate_id, c.name AS candidate_name,
                           cs.job_id, cs.score, cs.skill_match, cs.experience_match,
                           cs.project_match, cs.semantic_match, cs.decision,
                           cs.strengths, cs.missing_skills, cs.risk_flags, cs.reasoning,
                           cs.retrieved_snippets, cs.created_at, cs.updated_at,
                           cs.screening_duration_ms
                    FROM candidate_screenings cs
                    INNER JOIN candidates c ON c.candidate_id = cs.candidate_id
                    WHERE cs.job_id = $1::uuid
                    ORDER BY cs.score DESC, cs.semantic_match DESC
                    LIMIT $2
                    """,
                    job_id,
                    limit,
                )
            except asyncpg.exceptions.UndefinedColumnError:
                rows = await conn.fetch(
                    """
                    SELECT cs.screening_id, cs.candidate_id, c.name AS candidate_name,
                           cs.job_id, cs.score, cs.skill_match, cs.experience_match,
                           cs.project_match, cs.semantic_match, cs.decision,
                           cs.strengths, cs.missing_skills, cs.risk_flags, cs.reasoning,
                           cs.retrieved_snippets, cs.created_at, cs.updated_at
                    FROM candidate_screenings cs
                    INNER JOIN candidates c ON c.candidate_id = cs.candidate_id
                    WHERE cs.job_id = $1::uuid
                    ORDER BY cs.score DESC, cs.semantic_match DESC
                    LIMIT $2
                    """,
                    job_id,
                    limit,
                )
        except asyncpg.exceptions.UndefinedTableError:
            return []
    out: list[dict[str, Any]] = []
    for row in rows:
        d = _screening_row_to_dict(row)
        d["candidate_name"] = row["candidate_name"]
        out.append(d)
    return out
