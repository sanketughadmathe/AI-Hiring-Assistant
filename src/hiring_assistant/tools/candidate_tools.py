"""
Candidate tools to manage candidates in AlloyDB.
"""

import asyncio
import re
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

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

ALLOWED_CANDIDATE_STATUSES = frozenset(
    {"Applied", "Screening", "Interview", "Offer", "Hired", "Rejected"}
)

_SQL_CANDIDATE_DETAIL = """
    SELECT c.candidate_id, c.name, c.email, c.phone, c.job_id, c.status,
           c.interview_scheduled, c.interview_datetime, c.notes, c.resume_text,
           c.created_at, c.updated_at, j.title AS job_title,
           cs.screening_duration_ms
    FROM candidates c
    LEFT JOIN jobs j ON c.job_id = j.job_id
    LEFT JOIN candidate_screenings cs ON cs.candidate_id = c.candidate_id
        AND c.job_id IS NOT NULL AND cs.job_id = c.job_id
    WHERE c.candidate_id = $1::uuid
"""

_SQL_CANDIDATE_DETAIL_NO_DURATION_MS = """
    SELECT c.candidate_id, c.name, c.email, c.phone, c.job_id, c.status,
           c.interview_scheduled, c.interview_datetime, c.notes, c.resume_text,
           c.created_at, c.updated_at, j.title AS job_title
    FROM candidates c
    LEFT JOIN jobs j ON c.job_id = j.job_id
    WHERE c.candidate_id = $1::uuid
"""

_SQL_CANDIDATE_DETAIL_LEGACY = """
    SELECT c.candidate_id, c.name, c.email, c.phone, c.job_id, c.status,
           c.interview_scheduled, c.interview_datetime, c.notes,
           c.created_at, c.updated_at, j.title AS job_title
    FROM candidates c
    LEFT JOIN jobs j ON c.job_id = j.job_id
    WHERE c.candidate_id = $1::uuid
"""


async def _fetch_candidate_detail_row(
    conn: asyncpg.Connection, candidate_id: str
) -> Optional[asyncpg.Record]:
    """Prefer resume_text (002) + screening duration (004); fall back when columns missing."""
    try:
        return await conn.fetchrow(_SQL_CANDIDATE_DETAIL, candidate_id)
    except asyncpg.exceptions.UndefinedColumnError:
        try:
            return await conn.fetchrow(_SQL_CANDIDATE_DETAIL_NO_DURATION_MS, candidate_id)
        except asyncpg.exceptions.UndefinedColumnError:
            return await conn.fetchrow(_SQL_CANDIDATE_DETAIL_LEGACY, candidate_id)


async def insert_candidate_record(
    name: str, email: str, phone: Optional[str], job_id: str
) -> Any:
    """
    Insert candidate row. Raises ValueError if job_id invalid.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        job_ok = await conn.fetchrow(
            "SELECT 1 FROM jobs WHERE job_id = $1::uuid",
            job_id,
        )
        if not job_ok:
            raise ValueError("invalid_job_id")
        try:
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
        except asyncpg.exceptions.UniqueViolationError:
            raise ValueError("candidate_already_exists")


async def delete_candidate_record(candidate_id: str) -> bool:
    """
    Delete a candidate by id. Related communications and interview_logs rows
    are removed via ON DELETE CASCADE.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM candidates WHERE candidate_id = $1::uuid",
            candidate_id,
        )
    return result == "DELETE 1"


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
    except ValueError as e:
        if str(e) == "candidate_already_exists":
            return f"Error: Candidate with email '{email_norm}' already exists."
        return "Error: No job found with that job ID."

    import asyncio

    from hiring_assistant.services.candidate_screening import (
        screen_candidate_apply_background,
    )

    asyncio.create_task(
        screen_candidate_apply_background(str(cid), str(job_id), force_refresh=False)
    )

    return (
        f"Successfully added candidate '{name_clean}' with ID: {cid}.\n\n"
        "Important: Ask the recruiter in your **next reply** whether they can upload this candidate's "
        "resume (PDF) in the HireAI web app: open **Pipeline**, click the candidate, then **Resume → "
        "Upload PDF** (or use **Add candidate** with optional PDF). Resumes power screening and vector search."
    )


def _format_job_details(
    job_description: Optional[str], job_requirements: Optional[List[str]]
) -> Tuple[str, str]:
    """
    Returns (plain_text, html) version of the job details block,
    ensuring 'About Us' is at the top and formatting is clean.
    """
    desc = (job_description or "").strip()
    # Remove bracketed placeholders
    desc = re.sub(r"\[.*?\]", "", desc).strip()

    # Identify standard sections using common headers
    # We look for headers like **About Us**, **The Role**, **Responsibilities** etc.
    section_patterns = {
        "about_us": [r"\*\*About\s+Us\*\*[:\s]*", r"About\s+the\s+Company[:\s]*"],
        "role": [r"\*\*The\s+Role\*\*[:\s]*", r"\*\*About\s+the\s+role\*\*[:\s]*", r"Job\s+Overview[:\s]*"],
        "responsibilities": [r"\*\*Responsibilities\*\*[:\s]*", r"\*\*What\s+you\s+will\s+do\*\*[:\s]*"],
        "why_join_us": [r"\*\*Why\s+Join\s+Us\*\*[:\s]*", r"\*\*Benefits\*\*[:\s]*"]
    }

    sections: Dict[str, str] = {}
    current_text = desc

    # This is a naive but effective way to split if the text is well-structured with these headers.
    # Otherwise we'll just treat it as one 'role' block.
    
    # We'll use the headers as split points
    all_headers = []
    for p_list in section_patterns.values():
        all_headers.extend(p_list)
    
    combined_pattern = "|".join(f"({p})" for p in all_headers)
    parts = re.split(combined_pattern, current_text, flags=re.IGNORECASE)
    
    # Re-assemble segments. This is a bit complex due to re.split behavior with groups.
    # For now, let's keep it simpler: if no clear sections, treat whole thing as description.
    
    about_us_content = ""
    # Try to find About Us specifically
    for p in section_patterns["about_us"]:
        m = re.search(fr"{p}(.*?)(?=\*\*|$)", current_text, re.DOTALL | re.IGNORECASE)
        if m and m.group(1).strip():
            about_us_content = m.group(1).strip()
            # Remove this from the main description for reordering
            desc = desc.replace(m.group(0) + m.group(1), "").strip()
            break
            
    if not about_us_content:
        about_us_content = settings.default_about_us

    # Build Plain Text
    plain_parts = ["\n--- Job Details ---"]
    plain_parts.append(f"\nAbout Us:\n{about_us_content}")
    if desc:
        plain_parts.append(f"\nPosition Details:\n{desc}")
    
    reqs = job_requirements or []
    non_empty_reqs = [str(r).strip() for r in reqs if r and str(r).strip()]
    if non_empty_reqs:
        plain_parts.append("\nKey Requirements:")
        plain_parts.extend(f"- {r}" for r in non_empty_reqs)
    
    # Build HTML
    html_parts = [
        "<div style='font-family: sans-serif; color: #334155; line-height: 1.6;'>",
        "<hr style='border: 0; border-top: 1px solid #e2e8f0; margin: 20px 0;'>",
        f"<h3 style='color: #0f172a; margin-top: 0;'>About Us</h3>",
        f"<p style='margin-bottom: 20px;'>{about_us_content}</p>",
    ]
    
    if desc:
        # Improved markdown-to-HTML conversion
        html_desc = desc
        # Headers: ## Title
        html_desc = re.sub(r"^##\s+(.*)$", r"<h4 style='color: #334155; margin: 20px 0 10px 0;'>\1</h4>", html_desc, flags=re.MULTILINE)
        # Headers: ### Title
        html_desc = re.sub(r"^###\s+(.*)$", r"<h5 style='color: #475569; margin: 15px 0 5px 0;'>\1</h5>", html_desc, flags=re.MULTILINE)
        
        # Bold: **text**
        html_desc = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", html_desc)
        # Bullets: * text or - text
        html_desc = re.sub(r"^[*-]\s+(.*)$", r"<li>\1</li>", html_desc, flags=re.MULTILINE)
        
        # Structure the content into paragraphs and lists
        lines = html_desc.split("\n")
        processed_lines = []
        in_list = False
        
        for line in lines:
            line = line.strip()
            if not line:
                if in_list:
                    processed_lines.append("</ul>")
                    in_list = False
                continue
                
            if line.startswith("<li>"):
                if not in_list:
                    processed_lines.append("<ul style='margin-bottom: 20px;'>")
                    in_list = True
                processed_lines.append(line)
            else:
                if in_list:
                    processed_lines.append("</ul>")
                    in_list = False
                
                if line.startswith("<h"):
                    processed_lines.append(line)
                else:
                    # Treat regular lines as paragraphs if they aren't empty and not in a list
                    processed_lines.append(f"<p style='margin-bottom: 15px;'>{line}</p>")
                    
        if in_list:
            processed_lines.append("</ul>")
            
        html_desc = "\n".join(processed_lines)

        html_parts.append(f"<h3 style='color: #0f172a;'>The Role</h3>")
        html_parts.append(f"<div style='margin-bottom: 20px;'>{html_desc}</div>")
        
    if non_empty_reqs:
        html_parts.append(f"<h3 style='color: #0f172a;'>Key Requirements</h3>")
        html_parts.append("<ul style='margin-bottom: 20px;'>")
        html_parts.extend(f"<li>{r}</li>" for r in non_empty_reqs)
        html_parts.append("</ul>")
        
    html_parts.append("</div>")

    return "\n".join(plain_parts), "\n".join(html_parts)


def _status_change_email(
    name: str,
    job_title: Optional[str],
    new_status: str,
    *,
    job_description: Optional[str] = None,
    job_requirements: Optional[List[str]] = None,
) -> Tuple[str, str, str, str]:
    """
    Build (communication_type, subject, plain_body, html_body) for a pipeline status notification.
    """
    role = job_title or "the open position"
    plain_closing = "\n\nBest regards,\nThe Hiring Team"
    html_closing = "<p style='margin-top: 30px;'>Best regards,<br><strong>The Hiring Team</strong></p>"

    # Format JD block (returns Tuple[plain, html])
    jd_plain, jd_html = _format_job_details(job_description, job_requirements)

    def wrap_html(content: str) -> str:
        return f"<div style='font-family: Arial, sans-serif; font-size: 16px; color: #334115; max-width: 600px;'>{content}{html_closing}</div>"

    # Preparation for status-specific content
    interview_text = f"Great news — your application for {role} has moved to the interview stage. We'll reach out shortly with scheduling details or next steps."
    screening_text = f"Thank you for your interest. Your application for {role} is now under review by our team."

    templates = {
        "Applied": (
            "acknowledgement",
            f"Application update – {role}",
            f"Hi {name},\n\nYour application for {role} is recorded as Applied. We'll keep you informed as we review your profile.{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>Your application for <strong>{role}</strong> is recorded as <strong>Applied</strong>. We'll keep you informed as we review your profile.</p>")
        ),
        "Screening": (
            "follow_up",
            f"Update on your application – {role}",
            f"Hi {name},\n\n{screening_text}{jd_plain}{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>{screening_text}</p>{jd_html}")
        ),
        "Interview": (
            "interview_invite",
            f"Next steps: Interview – {role}",
            f"Hi {name},\n\n{interview_text}{jd_plain}{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>{interview_text}</p>{jd_html}")
        ),
        "Offer": (
            "offer",
            f"Update regarding {role}",
            f"Hi {name},\n\nWe have an update on your application for {role}. Please watch for a separate message with offer details.{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>We have an update on your application for <strong>{role}</strong>. Please watch for a separate message with offer details, or reply if you have questions.</p>")
        ),
        "Hired": (
            "follow_up",
            f"Congratulations – {role}",
            f"Hi {name},\n\nWe're pleased to confirm your status as Hired for {role}. Our team will follow up with onboarding information.{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>We're pleased to confirm your status as <strong>Hired</strong> for <strong>{role}</strong>. Our team will follow up with onboarding information.</p>")
        ),
        "Rejected": (
            "rejection",
            f"Update on your application – {role}",
            f"Hi {name},\n\nThank you for the time you invested in applying for {role}. After careful consideration, we will not be moving forward with your candidacy at this time.{plain_closing}",
            wrap_html(f"<p>Hi {name},</p><p>Thank you for the time you invested in applying for <strong>{role}</strong>.</p><p>After careful consideration, we will not be moving forward with your candidacy at this time.</p>")
        ),
    }
    return templates[new_status]


async def update_status(
    candidate_id: str,
    new_status: str,
    notify_candidate: bool = True,
) -> str:
    """
    Updates the hiring pipeline status of a candidate.

    When ``notify_candidate`` is True (default), sends the templated notification email
    and logs it. Set ``notify_candidate`` to False when another agent (e.g. email_agent)
    already sent a custom Gmail message for this transition so the candidate is not
    emailed twice.

    Args:
        candidate_id: The UUID of the candidate.
        new_status: Must be one of ('Applied', 'Screening', 'Interview', 'Offer', 'Hired', 'Rejected').
        notify_candidate: If True, send templated email + log_communication; if False, DB-only update.

    Returns:
        Status update confirmation, including whether the email was sent.
    """
    if new_status not in ALLOWED_CANDIDATE_STATUSES:
        return f"Error: Invalid status. Must be one of {tuple(sorted(ALLOWED_CANDIDATE_STATUSES))}."

    pool = await get_db_pool()
    async with pool.acquire() as conn:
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
        if not notify_candidate:
            return (
                f"Successfully updated status for {name} to {new_status}. "
                "No templated email sent (notify_candidate=false)."
            )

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
                if new_status in ("Interview", "Screening"):
                    job_description = jrow["description"]
                    job_requirements = jrow["requirements"]

        comm_type, subject, body, html_body = _status_change_email(
            name,
            job_title,
            new_status,
            job_description=job_description,
            job_requirements=job_requirements,
        )
        email_note = ""
        try:
            await asyncio.to_thread(send_gmail_message, email, subject, body, html_body=html_body)
            await log_communication(candidate_id, comm_type, subject, body)
            email_note = f" A notification email was sent to {email}."
        except Exception as exc:
            email_note = f" Status saved, but the notification email could not be sent: {exc}"

        return f"Successfully updated status for {name} to {new_status}.{email_note}"


async def get_pipeline_rows(
    job_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Pipeline rows for JSON APIs (web UI). Includes optional screening score/decision
    when candidate_screenings exists and matches candidate.job_id.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        has_screening = True
        has_screening_duration = True
        try:
            try:
                if job_id:
                    rows = await conn.fetch(
                        """
                        SELECT c.candidate_id, c.name, c.status, j.title AS job_title,
                               cs.score AS screening_score, cs.decision AS screening_decision,
                               cs.screening_duration_ms AS screening_duration_ms
                        FROM candidates c
                        JOIN jobs j ON c.job_id = j.job_id
                        LEFT JOIN candidate_screenings cs
                          ON cs.candidate_id = c.candidate_id AND cs.job_id = c.job_id
                        WHERE c.job_id = $1::uuid
                        ORDER BY c.created_at DESC
                        """,
                        job_id,
                    )
                else:
                    rows = await conn.fetch(
                        """
                        SELECT c.candidate_id, c.name, c.status, j.title AS job_title,
                               cs.score AS screening_score, cs.decision AS screening_decision,
                               cs.screening_duration_ms AS screening_duration_ms
                        FROM candidates c
                        LEFT JOIN jobs j ON c.job_id = j.job_id
                        LEFT JOIN candidate_screenings cs
                          ON cs.candidate_id = c.candidate_id
                             AND c.job_id IS NOT NULL
                             AND cs.job_id = c.job_id
                        ORDER BY j.title NULLS LAST, c.created_at DESC
                        """
                    )
            except asyncpg.exceptions.UndefinedColumnError:
                has_screening_duration = False
                if job_id:
                    rows = await conn.fetch(
                        """
                        SELECT c.candidate_id, c.name, c.status, j.title AS job_title,
                               cs.score AS screening_score, cs.decision AS screening_decision
                        FROM candidates c
                        JOIN jobs j ON c.job_id = j.job_id
                        LEFT JOIN candidate_screenings cs
                          ON cs.candidate_id = c.candidate_id AND cs.job_id = c.job_id
                        WHERE c.job_id = $1::uuid
                        ORDER BY c.created_at DESC
                        """,
                        job_id,
                    )
                else:
                    rows = await conn.fetch(
                        """
                        SELECT c.candidate_id, c.name, c.status, j.title AS job_title,
                               cs.score AS screening_score, cs.decision AS screening_decision
                        FROM candidates c
                        LEFT JOIN jobs j ON c.job_id = j.job_id
                        LEFT JOIN candidate_screenings cs
                          ON cs.candidate_id = c.candidate_id
                             AND c.job_id IS NOT NULL
                             AND cs.job_id = c.job_id
                        ORDER BY j.title NULLS LAST, c.created_at DESC
                        """
                    )
        except asyncpg.exceptions.UndefinedTableError:
            has_screening = False
            has_screening_duration = False
            if job_id:
                rows = await conn.fetch(
                    """
                    SELECT c.candidate_id, c.name, c.status, j.title AS job_title
                    FROM candidates c
                    JOIN jobs j ON c.job_id = j.job_id
                    WHERE c.job_id = $1::uuid
                    ORDER BY c.created_at DESC
                    """,
                    job_id,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT c.candidate_id, c.name, c.status, j.title AS job_title
                    FROM candidates c
                    LEFT JOIN jobs j ON c.job_id = j.job_id
                    ORDER BY j.title NULLS LAST, c.created_at DESC
                    """
                )

    out: List[Dict[str, Any]] = []
    for row in rows:
        score_v: Optional[float] = None
        dec_v: Optional[str] = None
        dur_v: Optional[int] = None
        if has_screening:
            s = row["screening_score"]
            if s is not None:
                score_v = float(s)
            d = row["screening_decision"]
            if d:
                dec_v = str(d)
            if has_screening_duration:
                dm = row["screening_duration_ms"]
                if dm is not None:
                    dur_v = int(dm)
        role = row["job_title"] if row["job_title"] else "Unknown Role"
        out.append(
            {
                "candidate_id": str(row["candidate_id"]),
                "name": row["name"],
                "status": row["status"],
                "role": role,
                "screening_score": score_v,
                "screening_decision": dec_v,
                "screening_duration_ms": dur_v,
            }
        )
    return out


async def get_pipeline(job_id: Optional[str] = None) -> str:
    """
    Returns a view of the hiring pipeline, showing candidates and their statuses.
    Optionally filters by a specific job.

    Args:
        job_id: Optional string to filter the pipeline to a specific job.

    Returns:
        Formatted string representing the candidate pipeline.
    """
    rows = await get_pipeline_rows(job_id)
    if not rows:
        return "No candidates found in the pipeline."

    result = [f"Pipeline ({len(rows)} candidates):"]
    for r in rows:
        result.append(
            f"- {r['name']} [{r['status']}] (Role: {r['role']}) | ID: {r['candidate_id']}"
        )

    return "\n".join(result)



def _candidate_record_to_dict(row: Any) -> Dict[str, Any]:
    def iso(d: Any) -> Optional[str]:
        if d is None:
            return None
        return d.isoformat()

    jid = row["job_id"]
    dur_ms: Optional[int] = None
    try:
        dm = row["screening_duration_ms"]
        if dm is not None:
            dur_ms = int(dm)
    except (KeyError, IndexError):
        pass
    return {
        "candidate_id": str(row["candidate_id"]),
        "name": row["name"],
        "email": row["email"],
        "phone": row["phone"] or "",
        "job_id": str(jid) if jid else None,
        "job_title": row["job_title"] if row["job_title"] else None,
        "status": row["status"],
        "interview_scheduled": bool(row["interview_scheduled"]),
        "interview_datetime": iso(row["interview_datetime"]),
        "notes": row["notes"] or "",
        "resume_text": (row["resume_text"] or "") if "resume_text" in row else "",
        "created_at": iso(row["created_at"]),
        "updated_at": iso(row["updated_at"]),
        "screening_duration_ms": dur_ms,
    }


async def get_candidate_record(candidate_id: str) -> Optional[Dict[str, Any]]:
    """Return candidate row as a dict for JSON APIs, or None if not found."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await _fetch_candidate_detail_row(conn, candidate_id)
    if not row:
        return None
    d = _candidate_record_to_dict(row)
    jid = d.get("job_id")
    if jid:
        from hiring_assistant.services.candidate_screening import (
            get_cached_screening,
            screening_detail_for_api,
        )

        try:
            scr = await get_cached_screening(candidate_id, jid)
            d["screening"] = screening_detail_for_api(scr) if scr else None
        except Exception:
            d["screening"] = None
    else:
        d["screening"] = None
    return d


async def patch_candidate_record(
    candidate_id: str, updates: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """
    Partial update by key. `updates` must be non-empty.
    Returns updated candidate dict, or None if candidate not found.
    Raises ValueError for validation errors.
    """
    pool = await get_db_pool()
    now = dt.datetime.now(dt.UTC)
    async with pool.acquire() as conn:
        exists = await conn.fetchrow(
            "SELECT candidate_id FROM candidates WHERE candidate_id = $1::uuid",
            candidate_id,
        )
        if not exists:
            return None

        fragments: List[str] = []
        vals: List[Any] = []
        n = 1

        if "name" in updates:
            nm = (updates["name"] or "").strip()
            if not nm:
                raise ValueError("Name cannot be empty.")
            fragments.append(f"name = ${n}")
            vals.append(nm)
            n += 1

        if "email" in updates:
            email_norm = validate_candidate_email(
                updates["email"], settings.candidate_email_allowed_domains_set
            )
            fragments.append(f"email = ${n}")
            vals.append(email_norm)
            n += 1

        if "phone" in updates:
            raw_phone = normalize_phone_optional(updates["phone"])
            validate_phone_normalized(raw_phone)
            phone_store = normalize_phone_for_storage(raw_phone)
            fragments.append(f"phone = ${n}")
            vals.append(phone_store)
            n += 1

        if "status" in updates:
            st = updates["status"]
            if st not in ALLOWED_CANDIDATE_STATUSES:
                raise ValueError(
                    "Invalid status. Must be one of: "
                    + ", ".join(sorted(ALLOWED_CANDIDATE_STATUSES))
                )
            fragments.append(f"status = ${n}")
            vals.append(st)
            n += 1

        if "notes" in updates:
            note_val = updates["notes"]
            fragments.append(f"notes = ${n}")
            vals.append(None if note_val is None else str(note_val))
            n += 1

        if "resume_text" in updates:
            rt = updates["resume_text"]
            fragments.append(f"resume_text = ${n}")
            vals.append(None if rt is None else str(rt))
            n += 1

        if "job_id" in updates:
            jid = updates["job_id"]
            if jid is None:
                fragments.append("job_id = NULL")
            else:
                job_ok = await conn.fetchrow(
                    "SELECT 1 FROM jobs WHERE job_id = $1::uuid",
                    jid,
                )
                if not job_ok:
                    raise ValueError("Invalid job_id: no matching job.")
                fragments.append(f"job_id = ${n}::uuid")
                vals.append(jid)
                n += 1

        if not fragments:
            row = await _fetch_candidate_detail_row(conn, candidate_id)
            return _candidate_record_to_dict(row) if row else None

        fragments.append(f"updated_at = ${n}")
        vals.append(now)
        n += 1
        wid = n
        vals.append(candidate_id)
        sql = (
            f"UPDATE candidates SET {', '.join(fragments)} "
            f"WHERE candidate_id = ${wid}::uuid"
        )
        try:
            await conn.execute(sql, *vals)
        except asyncpg.exceptions.UndefinedColumnError as e:
            if "resume_text" in str(e).lower():
                raise ValueError(
                    "resume_text column missing: run migration 002 (scripts/apply_screening_migration.sh) "
                    "on the same database as DATABASE_URL. If the API runs in Docker and Postgres is from "
                    "`docker compose`, use the host port mapped in docker-compose.yml (default 5432)."
                ) from e
            raise

        row = await _fetch_candidate_detail_row(conn, candidate_id)
        return _candidate_record_to_dict(row) if row else None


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
