"""
Analytics dashboard: aggregated read-only queries over candidates + screenings.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import asyncpg

from hiring_assistant.config import settings
from hiring_assistant.db.connection import get_db_pool

logger = logging.getLogger(__name__)

PIPELINE_STATUSES = (
    "Applied",
    "Screening",
    "Interview",
    "Offer",
    "Hired",
    "Rejected",
)


def _normalize_job_filter(job_id: Optional[str]) -> tuple[bool, Optional[str]]:
    """Returns (is_all_jobs, uuid_str_or_none)."""
    if not job_id or str(job_id).strip().lower() in ("", "all"):
        return True, None
    return False, str(job_id).strip()


async def fetch_analytics_dashboard(job_id: Optional[str] = None) -> dict[str, Any]:
    """
    Single payload for the analytics UI: metrics, pipeline counts, candidates, skill gaps.
    Only candidates with job_id IS NOT NULL are included. job_id=None or 'all' = all assigned roles.
    """
    is_all, jid = _normalize_job_filter(job_id)
    empty = _empty_payload(is_all, jid)

    pool = await get_db_pool()
    try:
        async with pool.acquire() as conn:
            return await _fetch_with_conn(conn, is_all, jid)
    except asyncpg.exceptions.UndefinedTableError:
        logger.warning("analytics: candidate_screenings or related table missing")
        return empty


def _empty_payload(is_all: bool, jid: Optional[str]) -> dict[str, Any]:
    return {
        "job_id": "all" if is_all else jid,
        "metrics": {
            "total_applicants": 0,
            "screened_count": 0,
            "avg_screening_ms": None,
            "screening_reject_pct": None,
            "avg_jd_bias_score": None,
        },
        "manual_hours_per_candidate": settings.dashboard_manual_hours_per_candidate,
        "hours_saved_estimate": 0.0,
        "pipeline_status_counts": {s: 0 for s in PIPELINE_STATUSES},
        "candidates": [],
        "top_skill_gaps": [],
    }


async def _fetch_with_conn(
    conn: asyncpg.Connection, is_all: bool, jid: Optional[str]
) -> dict[str, Any]:
    job_sql, job_args = _job_predicate(is_all, jid)

    # --- pipeline status counts ---
    rows_pc = await conn.fetch(
        f"""
        SELECT c.status, COUNT(*)::int AS n
        FROM candidates c
        WHERE {job_sql}
        GROUP BY c.status
        """,
        *job_args,
    )
    pipeline_counts: dict[str, int] = {s: 0 for s in PIPELINE_STATUSES}
    for r in rows_pc:
        st = r["status"]
        if st in pipeline_counts:
            pipeline_counts[st] = int(r["n"])

    total_row = await conn.fetchrow(
        f"SELECT COUNT(*)::int AS n FROM candidates c WHERE {job_sql}",
        *job_args,
    )
    total_applicants = int(total_row["n"]) if total_row else 0

    screened_row = await conn.fetchrow(
        f"""
        SELECT COUNT(DISTINCT cs.candidate_id)::int AS n
        FROM candidate_screenings cs
        INNER JOIN candidates c ON c.candidate_id = cs.candidate_id AND c.job_id = cs.job_id
        WHERE {job_sql}
        """,
        *job_args,
    )
    screened_count = int(screened_row["n"]) if screened_row else 0

    reject_row = await conn.fetchrow(
        f"""
        SELECT
            COUNT(*)::int AS total,
            COUNT(*) FILTER (WHERE cs.decision = 'REJECT')::int AS rejects
        FROM candidate_screenings cs
        INNER JOIN candidates c ON c.candidate_id = cs.candidate_id AND c.job_id = cs.job_id
        WHERE {job_sql}
        """,
        *job_args,
    )
    screening_reject_pct: Optional[float] = None
    if reject_row and int(reject_row["total"] or 0) > 0:
        screening_reject_pct = round(
            100.0 * int(reject_row["rejects"] or 0) / int(reject_row["total"]),
            1,
        )

    avg_ms: Optional[float] = None
    try:
        avg_row = await conn.fetchrow(
            f"""
            SELECT AVG(cs.screening_duration_ms)::float AS a
            FROM candidate_screenings cs
            INNER JOIN candidates c ON c.candidate_id = cs.candidate_id AND c.job_id = cs.job_id
            WHERE {job_sql}
              AND cs.screening_duration_ms IS NOT NULL
            """,
            *job_args,
        )
        if avg_row and avg_row["a"] is not None:
            avg_ms = float(avg_row["a"])
    except asyncpg.exceptions.UndefinedColumnError:
        pass

    avg_jd_bias: Optional[float] = None
    try:
        if is_all:
            bias_row = await conn.fetchrow(
                """
                SELECT AVG(bias_score)::float AS a
                FROM jobs
                WHERE bias_checked_at IS NOT NULL
                """
            )
        else:
            bias_row = await conn.fetchrow(
                """
                SELECT bias_score::float AS a
                FROM jobs
                WHERE job_id = $1::uuid
                """,
                jid,
            )
        if bias_row and bias_row["a"] is not None:
            avg_jd_bias = round(float(bias_row["a"]), 1)
    except asyncpg.exceptions.UndefinedColumnError:
        pass

    cand_rows = await conn.fetch(
        f"""
        SELECT
            c.candidate_id,
            c.name,
            c.status,
            cs.score,
            cs.decision,
            cs.reasoning,
            cs.skill_match,
            cs.experience_match,
            cs.project_match,
            cs.semantic_match
        FROM candidates c
        LEFT JOIN candidate_screenings cs
          ON cs.candidate_id = c.candidate_id AND cs.job_id = c.job_id
        WHERE {job_sql}
        ORDER BY cs.score DESC NULLS LAST, c.name ASC NULLS LAST
        LIMIT 50
        """,
        *job_args,
    )
    candidates: list[dict[str, Any]] = []
    for r in cand_rows:
        score = r["score"]
        candidates.append(
            {
                "candidate_id": str(r["candidate_id"]),
                "name": r["name"] or "",
                "status": r["status"] or "",
                "score": float(score) if score is not None else None,
                "decision": str(r["decision"]).strip() if r["decision"] else None,
                "reasoning": (r["reasoning"] or "").strip() if r["reasoning"] else None,
                "skill_match": float(r["skill_match"]) if r["skill_match"] is not None else None,
                "experience_match": float(r["experience_match"])
                if r["experience_match"] is not None
                else None,
                "project_match": float(r["project_match"]) if r["project_match"] is not None else None,
                "semantic_match": float(r["semantic_match"])
                if r["semantic_match"] is not None
                else None,
            }
        )

    gap_rows = await conn.fetch(
        f"""
        SELECT ms.skill AS skill, COUNT(*)::int AS cnt
        FROM candidate_screenings cs
        INNER JOIN candidates c ON c.candidate_id = cs.candidate_id AND c.job_id = cs.job_id
        CROSS JOIN LATERAL jsonb_array_elements_text(
            COALESCE(cs.missing_skills, '[]'::jsonb)
        ) AS ms(skill)
        WHERE cs.decision = 'REJECT'
          AND {job_sql}
        GROUP BY ms.skill
        ORDER BY cnt DESC
        LIMIT 8
        """,
        *job_args,
    )
    top_skill_gaps = [
        {"skill": str(r["skill"]), "count": int(r["cnt"])} for r in gap_rows if r["skill"]
    ]

    manual_h = float(settings.dashboard_manual_hours_per_candidate)
    hours_saved = round(screened_count * manual_h, 1)

    return {
        "job_id": "all" if is_all else jid,
        "metrics": {
            "total_applicants": total_applicants,
            "screened_count": screened_count,
            "avg_screening_ms": round(avg_ms, 1) if avg_ms is not None else None,
            "screening_reject_pct": screening_reject_pct,
            "avg_jd_bias_score": avg_jd_bias,
        },
        "manual_hours_per_candidate": manual_h,
        "hours_saved_estimate": hours_saved,
        "pipeline_status_counts": pipeline_counts,
        "candidates": candidates,
        "top_skill_gaps": top_skill_gaps,
    }


def _job_predicate(is_all: bool, jid: Optional[str]) -> tuple[str, list[Any]]:
    if is_all:
        return "c.job_id IS NOT NULL", []
    return "c.job_id = $1::uuid", [jid]
