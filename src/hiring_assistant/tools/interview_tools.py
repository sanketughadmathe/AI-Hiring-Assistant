"""
Interview logging tools for the Hiring Assistant agents.
These manage interview records in the AlloyDB database natively, while the agent uses
MCP tools simultaneously to actually schedule the events on Google Calendar.
"""

from typing import Optional
from datetime import datetime, timedelta, timezone

from hiring_assistant.db.connection import get_db_pool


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
    proposed_start_iso: str,
    duration_minutes: int = 60,
    exclude_interview_log_id: Optional[str] = None,
) -> str:
    """
    Check the hiring database for existing scheduled interviews with the same interviewer
    that overlap the proposed time window. Call this BEFORE creating a Google Calendar event.

    Args:
        interviewer: Interviewer name or email (must match how past logs were stored; comparison is case-insensitive).
        proposed_start_iso: Proposed interview start in ISO 8601 format.
        duration_minutes: Length of the proposed slot and assumed length of existing bookings (default 60).
        exclude_interview_log_id: When rescheduling, pass the log_id to ignore that row.

    Returns:
        Whether the slot is clear in the DB, or a list of conflicts so you can ask for another time.
    """
    if duration_minutes < 15 or duration_minutes > 480:
        return "Error: duration_minutes should be between 15 and 480."

    try:
        proposed_start = _parse_iso_datetime(proposed_start_iso)
    except Exception:
        return f"Error: Could not parse proposed_start_iso: {proposed_start_iso}"

    proposed_end = proposed_start + timedelta(minutes=duration_minutes)

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT log_id, scheduled_at, status, candidate_id
            FROM interview_logs
            WHERE status IN ('scheduled', 'rescheduled')
              AND scheduled_at IS NOT NULL
              AND lower(trim(COALESCE(interviewer, ''))) = lower(trim(COALESCE($1::text, '')))
            ORDER BY scheduled_at
            """,
            interviewer.strip(),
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
            "DATABASE CONFLICT: This interviewer already has a scheduled interview that overlaps "
            f"the proposed slot ({proposed_start.isoformat()} – {proposed_end.isoformat()}, "
            f"{duration_minutes} min).\n"
            "Overlapping bookings:\n"
            + "\n".join(conflicts)
            + "\n\nDo NOT create the calendar event yet. Tell the user briefly what conflicts, "
            "and ask them for ONE alternative date/time. When they reply, call this tool again "
            "with the new proposed time before scheduling."
        )

    return (
        f"DATABASE OK: No overlapping scheduled interviews for interviewer '{interviewer.strip()}' "
        f"in the proposed window ({proposed_start.isoformat()} – {proposed_end.isoformat()}). "
        "You may proceed to create the Google Calendar event, then call create_interview_log."
    )

async def create_interview_log(candidate_id: str, calendar_event_id: str, scheduled_at: str, interviewer: str) -> str:
    """
    Creates an interview log in the database after scheduling it in Google Calendar.
    
    Args:
        candidate_id: The UUID of the candidate being interviewed.
        calendar_event_id: The ID returned by Google Calendar for this event.
        scheduled_at: The datetime of the interview (ISO format string).
        interviewer: The name or email of the interviewer.
        
    Returns:
        Confirmation message with the new log ID.
    """
    try:
        dt_obj = _parse_iso_datetime(scheduled_at)
    except Exception:
        return f"Error: Invalid datetime format for scheduled_at: {scheduled_at}"

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        # Also automatically update candidate status to 'Interview' and interview_scheduled to TRUE
        await conn.execute(
            """
            UPDATE candidates 
            SET status = 'Interview', interview_scheduled = TRUE, interview_datetime = $1, updated_at = NOW() 
            WHERE candidate_id = $2
            """,
            dt_obj, candidate_id
        )
        
        row = await conn.fetchrow(
            """
            INSERT INTO interview_logs (candidate_id, calendar_event_id, scheduled_at, interviewer, status)
            VALUES ($1, $2, $3, $4, 'scheduled')
            RETURNING log_id
            """,
            candidate_id, calendar_event_id, dt_obj, interviewer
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
