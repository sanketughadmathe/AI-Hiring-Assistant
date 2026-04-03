"""
Interview logging tools for the Hiring Assistant agents.
These manage interview records in the AlloyDB database natively, while the agent uses
MCP tools simultaneously to actually schedule the events on Google Calendar.
"""

from typing import List, Optional
from datetime import datetime

from hiring_assistant.db.connection import get_db_pool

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
    # LLM usually passes string (ISO 8601), so we parse it to a real datetime object for asyncpg
    try:
        from dateutil.parser import parse as parse_date
        dt_obj = parse_date(scheduled_at)
    except Exception:
        # Fallback to string handling if dateutil is not available
        try:
            dt_obj = datetime.fromisoformat(scheduled_at.replace('Z', '+00:00'))
        except ValueError:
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
