"""
Job-related tools for the Hiring Assistant agents.
These functions interact directly with the AlloyDB/PostgreSQL database to manage Job records.
"""

import json
from typing import Any, List, Optional

import asyncpg

from hiring_assistant.db.connection import get_db_pool
from hiring_assistant.services.jd_bias import analyze_jd_bias_safe, build_jd_text


async def list_jobs_records(status_filter: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Returns jobs as plain dicts for API/JSON consumers (job_id, title, status).
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if status_filter:
            rows = await conn.fetch(
                "SELECT job_id, title, status FROM jobs WHERE status = $1 ORDER BY created_at DESC",
                status_filter,
            )
        else:
            rows = await conn.fetch(
                "SELECT job_id, title, status FROM jobs ORDER BY created_at DESC"
            )
    return [
        {"job_id": str(row["job_id"]), "title": row["title"], "status": row["status"]}
        for row in rows
    ]

async def create_job_record(
    title: str, description: str, requirements: List[str]
) -> dict[str, Any]:
    """
    Insert a job row; run JD bias analysis (non-blocking for save — always inserts).

    Returns a dict: job_id, bias_detected, bias_score, bias_flags (list of dicts), bias_summary.
    """
    jd_text = build_jd_text(title, description, requirements)
    bias_result, checked_at = await analyze_jd_bias_safe(jd_text)
    flags_payload = [f.model_dump() for f in bias_result.flags]

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO jobs (
                    title, description, requirements,
                    bias_score, bias_detected, bias_flags, bias_summary, bias_checked_at
                )
                VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8)
                RETURNING job_id
                """,
                title,
                description,
                requirements,
                bias_result.bias_score,
                bias_result.bias_detected,
                json.dumps(flags_payload),
                bias_result.summary or None,
                checked_at,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            row = await conn.fetchrow(
                """
                INSERT INTO jobs (title, description, requirements)
                VALUES ($1, $2, $3)
                RETURNING job_id
                """,
                title,
                description,
                requirements,
            )
            return {
                "job_id": str(row["job_id"]),
                "bias_detected": False,
                "bias_score": 0,
                "bias_flags": [],
                "bias_summary": "Bias columns missing; run migration 006_jobs_bias.sql.",
            }

    return {
        "job_id": str(row["job_id"]),
        "bias_detected": bias_result.bias_detected,
        "bias_score": bias_result.bias_score,
        "bias_flags": flags_payload,
        "bias_summary": bias_result.summary or "",
    }


async def create_job(title: str, description: str, requirements: List[str]) -> str:
    """
    Creates a new job posting in the database.

    Args:
        title: The title of the job (e.g., 'Senior Python Engineer').
        description: A comprehensive description of the role and responsibilities.
        requirements: A list of requirements and qualifications for the role.

    Returns:
        A success message containing the generated job_id.
    """
    data = await create_job_record(title, description, requirements)
    job_id = data["job_id"]
    msg = f"Successfully created job '{title}' with ID: {job_id}"
    if data.get("bias_detected"):
        msg += (
            f"\n\nJD bias check flagged potential issues (score {data['bias_score']}/100). "
            "Review wording in the HireAI JD Builder for inclusivity."
        )
    return msg


async def get_job_record(job_id: str) -> Optional[dict[str, Any]]:
    """
    Return job fields as a JSON-serializable dict, or ``None`` if not found.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                SELECT job_id, title, description, requirements, status,
                       bias_score, bias_detected, bias_flags, bias_summary, bias_checked_at
                FROM jobs WHERE job_id = $1
                """,
                job_id,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            row = await conn.fetchrow(
                """
                SELECT job_id, title, description, requirements, status
                FROM jobs WHERE job_id = $1
                """,
                job_id,
            )
    if not row:
        return None
    raw_req = row["requirements"] or []
    requirements = [str(r).strip() for r in raw_req if r and str(r).strip()]
    out: dict[str, Any] = {
        "job_id": str(row["job_id"]),
        "title": row["title"] or "",
        "description": (row["description"] or "") if row["description"] is not None else "",
        "requirements": requirements,
        "status": row["status"] or "open",
    }
    if "bias_score" in row.keys():
        bf = row["bias_flags"]
        if bf is None:
            flags: list[Any] = []
        elif isinstance(bf, list):
            flags = bf
        else:
            flags = []
        checked = row["bias_checked_at"]
        out["bias_score"] = int(row["bias_score"] or 0)
        out["bias_detected"] = bool(row["bias_detected"])
        out["bias_flags"] = flags
        out["bias_summary"] = (row["bias_summary"] or "") if row["bias_summary"] else ""
        out["bias_checked_at"] = checked.isoformat() if checked else None
    else:
        out["bias_score"] = 0
        out["bias_detected"] = False
        out["bias_flags"] = []
        out["bias_summary"] = ""
        out["bias_checked_at"] = None
    return out


async def delete_job_record(job_id: str) -> bool:
    """Delete a job by id. Returns whether a row was removed."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        result = await conn.execute("DELETE FROM jobs WHERE job_id = $1", job_id)
    return result == "DELETE 1"


async def get_job(job_id: str) -> str:
    """
    Retrieves the details of a specific job by its ID.
    
    Args:
        job_id: The UUID of the job to retrieve.
        
    Returns:
        A string formatted representation of the job details, or an error message if not found.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM jobs WHERE job_id = $1",
            job_id
        )
        if not row:
            return f"Error: No job found with ID {job_id}"
            
        return (
            f"Job ID: {row['job_id']}\n"
            f"Title: {row['title']}\n"
            f"Status: {row['status']}\n"
            f"Description: {row['description']}\n"
            f"Requirements: {', '.join(row['requirements']) if row['requirements'] else 'None'}"
        )


async def update_job(
    job_id: str, 
    title: Optional[str] = None, 
    description: Optional[str] = None, 
    requirements: Optional[List[str]] = None, 
    status: Optional[str] = None
) -> str:
    """
    Updates an existing job. Only the provided fields will be updated.
    
    Args:
        job_id: The UUID of the job to update.
        title: The new title, if updating.
        description: The new description, if updating.
        requirements: The new list of requirements, if updating.
        status: The new status ('open', 'closed', 'draft', 'paused'), if updating.
        
    Returns:
        A success message or an error if the job was not found.
    """
    updates = []
    values = []
    
    if title is not None:
        values.append(title)
        updates.append(f"title = ${len(values)}")
    if description is not None:
        values.append(description)
        updates.append(f"description = ${len(values)}")
    if requirements is not None:
        values.append(requirements)
        updates.append(f"requirements = ${len(values)}")
    if status is not None:
        values.append(status)
        updates.append(f"status = ${len(values)}")
        
    if not updates:
        return "No fields provided to update."
        
    import datetime
    values.append(datetime.datetime.now(datetime.UTC))
    updates.append(f"updated_at = ${len(values)}")
    
    values.append(job_id)
    query = f"UPDATE jobs SET {', '.join(updates)} WHERE job_id = ${len(values)} RETURNING job_id"
    
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, *values)
        if not row:
            return f"Error: No job found with ID {job_id}"
            
    return f"Successfully updated job {job_id}."


async def list_jobs(status_filter: Optional[str] = None) -> str:
    """
    Lists jobs for recruiter-friendly chat: **titles only** (no job UUIDs).

    Args:
        status_filter: Optional status to filter by (e.g., 'open', 'closed', 'draft').

    Returns:
        A short bullet list. Use ``match_job_for_update`` before ``update_job`` when you need a job_id.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if status_filter:
            rows = await conn.fetch(
                "SELECT job_id, title, status FROM jobs WHERE status = $1 ORDER BY created_at DESC",
                status_filter,
            )
        else:
            rows = await conn.fetch(
                "SELECT job_id, title, status FROM jobs ORDER BY created_at DESC"
            )

        if not rows:
            return "No jobs found."

        if status_filter:
            header = f"Found {len(rows)} job(s) with status '{status_filter}':"
        else:
            header = f"Found {len(rows)} job(s):"
        lines = [header]
        for row in rows:
            title = (row["title"] or "").strip() or "(untitled role)"
            if status_filter:
                lines.append(f"- {title}")
            else:
                st = row["status"] or "unknown"
                lines.append(f"- {title} ({st})")

        return "\n".join(lines)


async def match_job_for_update(partial_title: str) -> str:
    """
    Resolve ``job_id`` when the user referred to a role by name (for ``update_job`` / ``get_job``).

    Case-insensitive substring match on title. If multiple rows match, returns all matches with
    job_ids so you can disambiguate; **do not paste raw job_ids into user-facing chat**—ask
    which title they mean, then use the matching job_id in tools only.
    """
    q = (partial_title or "").strip()
    if not q:
        return "Error: Provide a non-empty title or keyword to search."

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT job_id, title, status
            FROM jobs
            WHERE title ILIKE $1
            ORDER BY created_at DESC
            """,
            f"%{q}%",
        )

    if not rows:
        return f"No job found with title containing '{q}'. Try list_jobs or a different keyword."

    if len(rows) == 1:
        r = rows[0]
        tid = str(r["job_id"])
        return (
            f"Single match — use job_id `{tid}` for '{r['title']}' (status: {r['status']})."
        )

    out = [
        f"Multiple jobs match '{q}'. Pick one job_id for update_job (do not list UUIDs to the user—ask which role):"
    ]
    for r in rows:
        out.append(f"- {r['title']} | status={r['status']} | job_id={r['job_id']}")
    return "\n".join(out)
