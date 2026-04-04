"""
Candidate tools to manage candidates in AlloyDB.
"""

import asyncio
from typing import Any, List, Optional, Tuple

import asyncpg

from hiring_assistant.config import settings
from hiring_assistant.db.connection import get_db_pool
from hiring_assistant.integrations.gmail_client import send_gmail_message
from hiring_assistant.tools.communication_tools import log_communication
from hiring_assistant.validation.candidate_fields import (
    normalize_phone_for_storage,
    normalize_phone_optional,
    validate_candidate_email,
    validate_phone_normalized,
)


async def insert_candidate_record(
    name: str, email: str, phone: Optional[str], job_id: str
) -> Any:
    """
    Insert candidate row. Raises ValueError if job_id invalid.
    Raises asyncpg.UniqueViolationError on duplicate email.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        job_ok = await conn.fetchrow(
            "SELECT 1 FROM jobs WHERE job_id = $1::uuid",
            job_id,
        )
        if not job_ok:
            raise ValueError("invalid_job_id")
        row = await conn.fetchrow(
            """
            INSERT INTO candidates (name, email, phone, job_id, status)
            VALUES ($1, $2, $3, $4::uuid, 'Applied')
            RETURNING candidate_id
            """,
            name,
            email,
            phone,
            job_id,
        )
        return row["candidate_id"]


async def add_candidate(name: str, email: str, phone: Optional[str], job_id: str) -> str:
    """
    Adds a new candidate to the tracking system and assigns them to a job.

    Args:
        name: The full name of the candidate.
        email: The candidate's email address (allowed domains from settings).
        phone: The candidate's phone number (optional).
        job_id: The UUID of the job they are applying for.

    Returns:
        A success message with the new candidate ID, or an Error: ... string.
    """
    name_clean = (name or "").strip()
    if not name_clean:
        return "Error: Name is required."

    try:
        email_norm = validate_candidate_email(
            email, settings.candidate_email_allowed_domains_set
        )
    except ValueError as e:
        return f"Error: {e}"

    raw_phone = normalize_phone_optional(phone)
    try:
        validate_phone_normalized(raw_phone)
    except ValueError as e:
        return f"Error: {e}"
    phone_store = normalize_phone_for_storage(raw_phone)

    try:
        cid = await insert_candidate_record(name_clean, email_norm, phone_store, job_id)
    except ValueError:
        return "Error: No job found with that job ID."
    except asyncpg.exceptions.UniqueViolationError:
        return "Error: A candidate with this email already exists."

    return f"Successfully added candidate '{name_clean}' with ID: {cid}"


def _format_job_details_block(
    job_description: Optional[str], job_requirements: Optional[List[str]]
) -> str:
    """Plain-text block with JD + requirements for interview invite emails."""
    parts: list[str] = ["\n\n--- Job description ---\n"]
    desc = (job_description or "").strip()
    if desc:
        parts.append(desc)
    else:
        parts.append(
            "A detailed description is on file with our team; reply if you would like it resent."
        )
    reqs = job_requirements or []
    non_empty = [str(r).strip() for r in reqs if r and str(r).strip()]
    if non_empty:
        parts.append("\n\nKey requirements:\n")
        parts.extend(f"- {r}" for r in non_empty)
    parts.append("\n")
    return "".join(parts)


def _status_change_email(
    name: str,
    job_title: Optional[str],
    new_status: str,
    *,
    job_description: Optional[str] = None,
    job_requirements: Optional[List[str]] = None,
) -> Tuple[str, str, str]:
    """
    Build (communication_type, subject, body) for a pipeline status notification.
    communication_type must match log_communication valid types.
    """
    role = job_title or "the open position"
    closing = "\n\nBest regards,\nThe Hiring Team"

    interview_body = (
        f"Hi {name},\n\n"
        f"Great news — your application for {role} has moved to the interview stage. "
        f"We'll reach out shortly with scheduling details or next steps."
        f"{_format_job_details_block(job_description, job_requirements)}"
        f"{closing}"
    )

    templates = {
        "Applied": (
            "acknowledgement",
            f"Application update – {role}",
            f"Hi {name},\n\nYour application for {role} is recorded as Applied. We'll keep you informed as we review your profile.{closing}",
        ),
        "Screening": (
            "follow_up",
            f"Update on your application – {role}",
            f"Hi {name},\n\nThank you for your interest. Your application for {role} is now under review by our team.{closing}",
        ),
        "Interview": (
            "interview_invite",
            f"Next steps: Interview – {role}",
            interview_body,
        ),
        "Offer": (
            "offer",
            f"Update regarding {role}",
            f"Hi {name},\n\nWe have an update on your application for {role}. Please watch for a separate message with offer details, or reply if you have questions.{closing}",
        ),
        "Hired": (
            "follow_up",
            f"Congratulations – {role}",
            f"Hi {name},\n\nWe're pleased to confirm your status as Hired for {role}. Our team will follow up with onboarding information.{closing}",
        ),
        "Rejected": (
            "rejection",
            f"Update on your application – {role}",
            f"Hi {name},\n\nThank you for the time you invested in applying for {role}. After careful consideration, we will not be moving forward with your candidacy at this time.{closing}",
        ),
    }
    return templates[new_status]


async def update_status(candidate_id: str, new_status: str) -> str:
    """
    Updates the hiring pipeline status of a candidate.

    After a successful update, sends a templated notification email to the candidate
    via Gmail (when credentials are configured) and logs the message in communications.

    Args:
        candidate_id: The UUID of the candidate.
        new_status: Must be one of ('Applied', 'Screening', 'Interview', 'Offer', 'Hired', 'Rejected').

    Returns:
        Status update confirmation, including whether the email was sent.
    """
    valid_statuses = ('Applied', 'Screening', 'Interview', 'Offer', 'Hired', 'Rejected')
    if new_status not in valid_statuses:
        return f"Error: Invalid status. Must be one of {valid_statuses}."
        
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        import datetime as dt

        row = await conn.fetchrow(
            """
            UPDATE candidates SET status = $1, updated_at = $2
            WHERE candidate_id = $3
            RETURNING name, email, job_id;
            """,
            new_status,
            dt.datetime.now(dt.UTC),
            candidate_id,
        )
        if not row:
            return f"Error: No candidate found with ID {candidate_id}"

        name = row["name"]
        email = row["email"]
        job_title: Optional[str] = None
        job_description: Optional[str] = None
        job_requirements: Optional[List[str]] = None
        if row["job_id"]:
            jrow = await conn.fetchrow(
                "SELECT title, description, requirements FROM jobs WHERE job_id = $1",
                row["job_id"],
            )
            if jrow:
                job_title = jrow["title"]
                if new_status == "Interview":
                    job_description = jrow["description"]
                    job_requirements = jrow["requirements"]

        comm_type, subject, body = _status_change_email(
            name,
            job_title,
            new_status,
            job_description=job_description,
            job_requirements=job_requirements,
        )
        email_note = ""
        try:
            await asyncio.to_thread(send_gmail_message, email, subject, body)
            await log_communication(candidate_id, comm_type, subject, body)
            email_note = f" A notification email was sent to {email}."
        except Exception as exc:
            email_note = f" Status saved, but the notification email could not be sent: {exc}"

        return f"Successfully updated status for {name} to {new_status}.{email_note}"


async def get_pipeline(job_id: Optional[str] = None) -> str:
    """
    Returns a view of the hiring pipeline, showing candidates and their statuses.
    Optionally filters by a specific job.
    
    Args:
        job_id: Optional string to filter the pipeline to a specific job.
        
    Returns:
        Formatted string representing the candidate pipeline.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if job_id:
            rows = await conn.fetch(
                """
                SELECT c.candidate_id, c.name, c.status, j.title 
                FROM candidates c 
                JOIN jobs j ON c.job_id = j.job_id 
                WHERE c.job_id = $1 
                ORDER BY c.created_at DESC
                """,
                job_id
            )
        else:
            rows = await conn.fetch(
                """
                SELECT c.candidate_id, c.name, c.status, j.title 
                FROM candidates c 
                LEFT JOIN jobs j ON c.job_id = j.job_id 
                ORDER BY j.title, c.created_at DESC
                """
            )
            
        if not rows:
            return "No candidates found in the pipeline."
            
        result = [f"Pipeline ({len(rows)} candidates):"]
        for row in rows:
            role = row['title'] if row['title'] else "Unknown Role"
            result.append(f"- {row['name']} [{row['status']}] (Role: {role}) | ID: {row['candidate_id']}")
            
        return "\n".join(result)


async def get_candidate(candidate_id: str) -> str:
    """
    Retrieves full details about a specific candidate.
    
    Args:
        candidate_id: The UUID of the candidate.
        
    Returns:
        A detailed formatted string of the candidate's profile.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT c.*, j.title 
            FROM candidates c 
            LEFT JOIN jobs j ON c.job_id = j.job_id 
            WHERE c.candidate_id = $1
            """,
            candidate_id
        )
        if not row:
            return f"Error: Candidate with ID {candidate_id} not found."
            
        return (
            f"Candidate ID: {row['candidate_id']}\n"
            f"Name: {row['name']}\n"
            f"Email: {row['email']}\n"
            f"Phone: {row['phone'] or 'N/A'}\n"
            f"Job Applied: {row['title'] or 'Unknown'} (Job ID: {row['job_id']})\n"
            f"Status: {row['status']}\n"
            f"Interview Scheduled: {row['interview_scheduled']}\n"
            f"Interview Datetime: {row['interview_datetime'] or 'Not set'}\n"
            f"Notes: {row['notes'] or 'None'}"
        )


async def search_candidates_by_name(partial_name: str) -> str:
    """
    Searches for candidates whose name matches the given search string.
    
    Args:
        partial_name: The name or partial name to search for.
        
    Returns:
        List of matching candidates with their IDs and current statuses.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT c.candidate_id, c.name, c.email, c.status, j.title 
            FROM candidates c 
            LEFT JOIN jobs j ON c.job_id = j.job_id 
            WHERE c.name ILIKE $1
            ORDER BY c.name
            """,
            f"%{partial_name}%"
        )
        if not rows:
            return f"No candidates found matching the name '{partial_name}'."
            
        result = [f"Found {len(rows)} matching candidates for '{partial_name}':"]
        for row in rows:
            role = row['title'] if row['title'] else "Unknown Role"
            result.append(f"- Name: {row['name']} | Email: {row['email']} | Status: [{row['status']}] | Role: {role} | ID: {row['candidate_id']}")
            
        return "\n".join(result)
