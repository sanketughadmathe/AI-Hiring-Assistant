"""
Agent tools: screen candidates against a job, batch screen, rank by stored scores, semantic search in Postgres.
"""

from __future__ import annotations

import logging

from hiring_assistant.services.candidate_screening import (
    format_screening_summary,
    list_candidate_ids_for_job,
    rank_screenings_for_job,
    run_screening,
)
from hiring_assistant.services.resume_embeddings import (
    embed_query_text,
    semantic_rank_candidates_for_job,
)
from hiring_assistant.tools.candidate_tools import get_candidate_record
from hiring_assistant.tools.job_tools import get_job_record

logger = logging.getLogger(__name__)


async def screen_candidate_for_job(
    candidate_id: str,
    job_id: str,
    force_refresh: bool = False,
) -> str:
    """
    Run (or return cached) screening for one candidate against a job.
    Uses resume vector retrieval + Gemini signal extraction + deterministic score.
    """
    cid = (candidate_id or "").strip()
    jid = (job_id or "").strip()
    if not cid or not jid:
        return "Error: candidate_id and job_id are required."
    try:
        result = await run_screening(cid, jid, force_refresh=force_refresh)
        rec = await get_candidate_record(cid)
        pool_name = (rec or {}).get("name") or ""
        return format_screening_summary(result, candidate_name=str(pool_name))
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        logger.exception("screen_candidate_for_job failed")
        return f"Error: screening failed: {e}"


async def screen_all_candidates_for_job(
    job_id: str,
    force_refresh: bool = False,
) -> str:
    """Screen every candidate linked to this job, then summarize counts."""
    jid = (job_id or "").strip()
    if not jid:
        return "Error: job_id is required."
    job = await get_job_record(jid)
    if not job:
        return f"Error: Job not found: {jid}"

    ids = await list_candidate_ids_for_job(jid)
    if not ids:
        return f"No candidates are linked to job {jid}."

    ok = 0
    errors: list[str] = []
    for cid in ids:
        try:
            await run_screening(cid, jid, force_refresh=force_refresh)
            ok += 1
        except Exception as e:
            errors.append(f"{cid}: {e}")

    parts = [
        f"Screened {ok}/{len(ids)} candidates for job '{job.get('title', jid)}' ({jid}).",
    ]
    if errors:
        parts.append("Failures:")
        parts.extend(f"- {e}" for e in errors[:10])
        if len(errors) > 10:
            parts.append(f"... and {len(errors) - 10} more.")
    parts.append("Use rank_candidates_for_job to see the ordered shortlist.")
    return "\n".join(parts)


async def rank_candidates_for_job(job_id: str, top_n: int = 10) -> str:
    """Return top candidates by stored screening score for this job."""
    jid = (job_id or "").strip()
    if not jid:
        return "Error: job_id is required."
    n = int(top_n) if top_n else 10
    rows = await rank_screenings_for_job(jid, top_n=n)
    if not rows:
        return (
            f"No screening rows for job {jid} yet. "
            "Run screen_candidate_for_job or screen_all_candidates_for_job first."
        )

    lines = [f"Top {len(rows)} candidates by screening score (job {jid}):"]
    for i, r in enumerate(rows, start=1):
        name = r.get("candidate_name") or r["candidate_id"]
        lines.append(
            f"{i}. {name} | score {r['score']} | {r['decision']} | "
            f"id {r['candidate_id']}"
        )
    return "\n".join(lines)


async def semantic_search_candidates_for_job(job_id: str, top_n: int = 10) -> str:
    """
    Rank applicants for this job by best pgvector chunk match to the job text (no full LLM screen).
    """
    jid = (job_id or "").strip()
    if not jid:
        return "Error: job_id is required."
    job = await get_job_record(jid)
    if not job:
        return f"Error: Job not found: {jid}"

    from hiring_assistant.services.candidate_screening import build_job_query_text

    job_text = build_job_query_text(job)
    n = int(top_n) if top_n else 10
    try:
        q_emb = await embed_query_text(job_text)
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        logger.exception("semantic_search embed failed")
        return f"Error: could not embed job: {e}"

    ranked = await semantic_rank_candidates_for_job(jid, q_emb, n)
    if not ranked:
        return (
            "No resume chunks indexed for candidates on this job. "
            "Set resume_text (or notes) and ensure migration 002 + embeddings ran."
        )

    lines = [
        f"Semantic resume match (pgvector) for '{job.get('title', jid)}' — top {len(ranked)}:",
    ]
    for i, (cid, sim) in enumerate(ranked, start=1):
        lines.append(f"{i}. candidate_id={cid} | similarity≈{sim:.3f}")
    return "\n".join(lines)
