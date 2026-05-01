"""
Interview logging tools for the Hiring Assistant agents.
These manage interview records in the AlloyDB database natively, while the agent uses
MCP tools simultaneously to actually schedule the events on Google Calendar.
"""

import asyncio
from typing import Optional
from datetime import datetime, timedelta, timezone

from hiring_assistant.db.connection import get_db_pool
from hiring_assistant.integrations.gmail_client import send_gmail_message
from hiring_assistant.tools.candidate_tools import get_candidate_record
from hiring_assistant.tools.communication_tools import log_communication


def _parse_iso_datetime(value: str) -> datetime:
    try:
        from dateutil.parser import parse as parse_date

        dt_obj = parse_date(value)
        if dt_obj.tzinfo is None:
            dt_obj = dt_obj.replace(tzinfo=timezone.utc)
        return dt_obj
    except Exception:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _intervals_overlap(
    a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime
) -> bool:
    return not (a_end <= b_start or a_start >= b_end)


async def check_interviewer_slot_availability(
    interviewer: str,
    interviewer_email: str,
    proposed_start_iso: str,
    duration_minutes: int = 60,
    exclude_interview_log_id: Optional[str] = None,
) -> str:
    """
    Check the hiring database for existing scheduled interviews with the same interviewer
    that overlap the proposed time window. Call this BEFORE creating a Google Calendar event.

    Args:
        interviewer: Interviewer's display name (stored for reference).
        interviewer_email: Interviewer's email address (required). Used as the primary
            conflict identifier — emails are unique, names are not.
        proposed_start_iso: Proposed interview start in ISO 8601 format.
        duration_minutes: Length of the proposed slot and assumed length of existing bookings (default 60).
        exclude_interview_log_id: When rescheduling, pass the log_id to ignore that row.

    Returns:
        Whether the slot is clear in the DB, or a list of conflicts so you can ask for another time.
    """
    if not interviewer_email or "@" not in interviewer_email:
        return "Error: interviewer_email is required and must be a valid email address."

    if duration_minutes < 15 or duration_minutes > 480:
        return "Error: duration_minutes should be between 15 and 480."

    try:
        proposed_start = _parse_iso_datetime(proposed_start_iso)
    except Exception:
        return f"Error: Could not parse proposed_start_iso: {proposed_start_iso}"

    proposed_end = proposed_start + timedelta(minutes=duration_minutes)
    email = interviewer_email.strip().lower()

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT log_id, scheduled_at, status, candidate_id
            FROM interview_logs
            WHERE status IN ('scheduled', 'rescheduled')
              AND scheduled_at IS NOT NULL
              AND lower(trim(COALESCE(interviewer_email, ''))) = $1
            ORDER BY scheduled_at
            """,
            email,
        )

    conflicts = []
    for row in rows:
        if exclude_interview_log_id and str(row["log_id"]) == exclude_interview_log_id:
            continue
        existing_start = row["scheduled_at"]
        if existing_start.tzinfo is None:
            existing_start = existing_start.replace(tzinfo=timezone.utc)
        existing_end = existing_start + timedelta(minutes=duration_minutes)
        if _intervals_overlap(proposed_start, proposed_end, existing_start, existing_end):
            conflicts.append(
                f"- Log {row['log_id']}: {existing_start.isoformat()} ({row['status']})"
            )

    if conflicts:
        return (
            f"DATABASE CONFLICT: {interviewer} ({email}) already has a scheduled interview that overlaps "
            f"the proposed slot ({proposed_start.isoformat()} – {proposed_end.isoformat()}, "
            f"{duration_minutes} min).\n"
            "Overlapping bookings:\n"
            + "\n".join(conflicts)
            + "\n\nDo NOT create the calendar event yet. Tell the user briefly what conflicts, "
            "and ask them for ONE alternative date/time. When they reply, call this tool again "
            "with the new proposed time before scheduling."
        )

    return (
        f"DATABASE OK: No overlapping scheduled interviews for {interviewer} ({email}) "
        f"in the proposed window ({proposed_start.isoformat()} – {proposed_end.isoformat()}). "
        "You may proceed to create the Google Calendar event, then call create_interview_log."
    )


async def create_interview_log(
    candidate_id: str,
    calendar_event_id: str,
    scheduled_at: str,
    interviewer: str,
    interviewer_email: str,
) -> str:
    """
    Creates an interview log in the database after scheduling it in Google Calendar.

    Args:
        candidate_id: The UUID of the candidate being interviewed.
        calendar_event_id: The ID returned by Google Calendar for this event.
        scheduled_at: The datetime of the interview (ISO format string).
        interviewer: The display name of the interviewer.
        interviewer_email: The email address of the interviewer (required).

    Returns:
        Confirmation message with the new log ID.
    """
    if not interviewer_email or "@" not in interviewer_email:
        return "Error: interviewer_email is required and must be a valid email address."

    try:
        dt_obj = _parse_iso_datetime(scheduled_at)
    except Exception:
        return f"Error: Invalid datetime format for scheduled_at: {scheduled_at}"

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            exists = await conn.fetchrow(
                "SELECT 1 AS ok FROM candidates WHERE candidate_id = $1::uuid",
                candidate_id,
            )
        except Exception:
            return (
                f"Error: candidate_id is not a valid UUID or query failed: {candidate_id!r}. "
                "Use search_candidates_by_name or get_candidate to obtain the real candidate_id from this database."
            )
        if not exists:
            return (
                f"Error: No candidate with id {candidate_id} exists in the database (cannot create interview log). "
                "Do not invent UUIDs. Call search_candidates_by_name or get_candidate / get_pipeline to find the "
                "correct candidate_id for this environment, then retry after creating the calendar event again if needed."
            )

        # Also automatically update candidate status to 'Interview' and interview_scheduled to TRUE
        await conn.execute(
            """
            UPDATE candidates
            SET status = 'Interview', interview_scheduled = TRUE, interview_datetime = $1, updated_at = NOW()
            WHERE candidate_id = $2::uuid
            """,
            dt_obj,
            candidate_id,
        )

        row = await conn.fetchrow(
            """
            INSERT INTO interview_logs
                (candidate_id, calendar_event_id, scheduled_at, interviewer, interviewer_email, status)
            VALUES ($1::uuid, $2, $3, $4, $5, 'scheduled')
            RETURNING log_id
            """,
            candidate_id,
            calendar_event_id,
            dt_obj,
            interviewer,
            interviewer_email.strip().lower(),
        )
        return f"Successfully logged interview with ID: {row['log_id']}. Candidate status updated to 'Interview'."



async def update_interview_status(log_id: str, status: str) -> str:
    """
    Updates the status of an existing interview.
    
    Args:
        log_id: The UUID of the interview log.
        status: The new status ('scheduled', 'completed', 'cancelled', 'rescheduled').
        
    Returns:
        Confirmation message.
    """
    valid_statuses = ('scheduled', 'completed', 'cancelled', 'rescheduled')
    if status not in valid_statuses:
        return f"Error: Status must be one of {valid_statuses}"
        
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE interview_logs SET status = $1 WHERE log_id = $2
            RETURNING candidate_id
            """,
            status, log_id
        )
        if not row:
            return f"Error: No interview log found with ID {log_id}"
            
        if status == 'cancelled':
            await conn.execute(
                "UPDATE candidates SET interview_scheduled = FALSE WHERE candidate_id = $1", 
                row['candidate_id']
            )
            
        return f"Successfully updated interview {log_id} to {status}."


async def get_interviews(candidate_id: Optional[str] = None) -> str:
    """
    Retrieves all interviews, optionally filtering by candidate.
    
    Args:
        candidate_id: Optional. Filter interviews to this specific candidate.
        
    Returns:
        Formatted string listing interviews.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if candidate_id:
            rows = await conn.fetch(
                """
                SELECT i.*, c.name FROM interview_logs i 
                JOIN candidates c ON i.candidate_id = c.candidate_id 
                WHERE i.candidate_id = $1 ORDER BY i.scheduled_at
                """,
                candidate_id
            )
        else:
            rows = await conn.fetch(
                """
                SELECT i.*, c.name FROM interview_logs i 
                JOIN candidates c ON i.candidate_id = c.candidate_id 
                ORDER BY i.scheduled_at
                """
            )
            
        if not rows:
            return "No interviews found."
            
        result = [f"Found {len(rows)} interviews:"]
        for row in rows:
            result.append(
                f"- Candidate: {row['name']} | Interviewer: {row['interviewer']} | "
                f"Status: {row['status']} | Date: {row['scheduled_at']} | Log ID: {row['log_id']}"
            )
        return "\n".join(result)


async def send_interview_scheduled_candidate_email(
    candidate_id: str,
    scheduled_at: str,
    interviewer: str,
    interviewer_email: str,
    meet_link: str = "",
    calendar_link: str = "",
    job_title: Optional[str] = None,
) -> str:
    """
    **Mandatory** after scheduling: email the candidate AND the interviewer with interview time,
    Google Meet link, calendar link, and invite them to reply by email.
    Call this **once** after ``create_interview_log`` succeeds (avoid duplicates).

    Args:
        candidate_id: UUID of the candidate.
        scheduled_at: Interview start in ISO 8601 (same as used for the calendar event).
        interviewer: Interviewer display name (shown in the emails).
        interviewer_email: Interviewer's email address (required — they will receive a notification too).
        meet_link: Google Meet join URL from ``create_calendar_event`` (may be empty).
        calendar_link: HTML link to the Google Calendar event (may be empty).
        job_title: Optional override; if omitted, loaded from the candidate's job assignment.
    """
    if not interviewer_email or "@" not in interviewer_email:
        return "Error: interviewer_email is required and must be a valid email address."

    record = await get_candidate_record(candidate_id)
    if not record:
        return f"Error: No candidate found with ID {candidate_id}."

    candidate_email = (record.get("email") or "").strip()
    if not candidate_email:
        return "Error: Candidate has no email address; cannot send interview notice."

    name = (record.get("name") or "there").strip()
    role = job_title if job_title is not None else (record.get("job_title") or "")
    role = (role or "").strip()

    try:
        dt_obj = _parse_iso_datetime(scheduled_at)
    except Exception:
        return f"Error: Could not parse scheduled_at: {scheduled_at}"

    when_str = dt_obj.strftime("%A, %B %d, %Y at %I:%M %p %Z").replace("  ", " ").strip()

    subject_role = role if role else "your application"
    subject = f"Interview scheduled — {subject_role}"

    def _build_links_section(lines: list) -> list:
        ml = (meet_link or "").strip()
        if ml:
            lines.append(f"Google Meet (video): {ml}")
            lines.append("")
        cl = (calendar_link or "").strip()
        if cl:
            lines.append(f"Calendar event: {cl}")
            lines.append("")
        return lines

    # --- Candidate email ---
    candidate_lines = [
        f"Hi {name},",
        "",
        f"Your interview is scheduled for {when_str}.",
        f"Interviewer: {interviewer}",
        "",
    ]
    candidate_lines = _build_links_section(candidate_lines)
    candidate_lines.extend([
        "Please reply to this email if you need a different time, have a conflict, or have any questions.",
        "",
        "Best regards,",
        "Hiring Team",
    ])
    candidate_body = "\n".join(candidate_lines)

    # --- Interviewer email ---
    interviewer_lines = [
        f"Hi {interviewer},",
        "",
        f"You have an interview scheduled with {name} on {when_str}.",
        f"Candidate: {name} ({candidate_email})",
        "",
    ]
    interviewer_lines = _build_links_section(interviewer_lines)
    interviewer_lines.extend([
        "Please reply to this email if you have any questions or scheduling conflicts.",
        "",
        "Best regards,",
        "Hiring Team",
    ])
    interviewer_body = "\n".join(interviewer_lines)
    interviewer_subject = f"Interview with {name} scheduled — {when_str}"

    errors = []

    # Send to candidate
    try:
        await asyncio.to_thread(send_gmail_message, candidate_email, subject, candidate_body)
    except Exception as exc:
        errors.append(f"candidate ({candidate_email}): {exc}")

    # Send to interviewer
    try:
        await asyncio.to_thread(send_gmail_message, interviewer_email.strip(), interviewer_subject, interviewer_body)
    except Exception as exc:
        errors.append(f"interviewer ({interviewer_email}): {exc}")

    if errors:
        return "Error sending email(s): " + "; ".join(errors)

    log_result = await log_communication(
        candidate_id, "interview_invite", subject, candidate_body
    )
    return (
        f"Sent interview notification to candidate ({candidate_email}) "
        f"and interviewer ({interviewer_email.strip()}). {log_result}"
    )

