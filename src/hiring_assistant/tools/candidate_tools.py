"""
Candidate tools to manage candidates in AlloyDB.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime

from hiring_assistant.db.connection import get_db_pool

async def add_candidate(name: str, email: str, phone: Optional[str], job_id: str) -> str:
    """
    Adds a new candidate to the tracking system and assigns them to a job.
    
    Args:
        name: The full name of the candidate.
        email: The candidate's email address.
        phone: The candidate's phone number.
        job_id: The UUID of the job they are applying for.
        
    Returns:
        A success message with the new candidate ID.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO candidates (name, email, phone, job_id, status)
            VALUES ($1, $2, $3, $4, 'Applied')
            RETURNING candidate_id
            """,
            name, email, phone, job_id
        )
        return f"Successfully added candidate '{name}' with ID: {row['candidate_id']}"


async def update_status(candidate_id: str, new_status: str) -> str:
    """
    Updates the hiring pipeline status of a candidate.
    
    Args:
        candidate_id: The UUID of the candidate.
        new_status: Must be one of ('Applied', 'Screening', 'Interview', 'Offer', 'Hired', 'Rejected').
        
    Returns:
        Status update confirmation.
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
            RETURNING name;
            """,
            new_status, dt.datetime.now(dt.UTC), candidate_id
        )
        if not row:
            return f"Error: No candidate found with ID {candidate_id}"
            
        return f"Successfully updated status for {row['name']} to {new_status}."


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
