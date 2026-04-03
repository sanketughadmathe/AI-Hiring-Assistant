"""
Communication logging tools for the Hiring Assistant.
Logs emails sent via the Gmail MCP Server into the local database.
"""

from typing import Optional
from datetime import datetime

from hiring_assistant.db.connection import get_db_pool

async def log_communication(candidate_id: str, type: str, subject: str, body: str) -> str:
    """
    Records an outgoing email or communication attached to a candidate.
    
    Args:
        candidate_id: UUID of the candidate.
        type: Must be 'acknowledgement', 'interview_invite', 'rejection', 'offer', 'follow_up', or 'other'.
        subject: Subject line of the email.
        body: The plain text body of the email.
        
    Returns:
        Log ID confirmation.
    """
    valid_types = ('acknowledgement', 'interview_invite', 'rejection', 'offer', 'follow_up', 'other')
    if type not in valid_types:
        return f"Error: Type must be one of {valid_types}"
        
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO communications (candidate_id, type, subject, body)
            VALUES ($1, $2, $3, $4)
            RETURNING comm_id
            """,
            candidate_id, type, subject, body
        )
        return f"Successfully logged {type} communication with ID: {row['comm_id']}."


async def get_communications(candidate_id: str) -> str:
    """
    Retrieves the communication history for a specific candidate.
    
    Args:
        candidate_id: The UUID of the candidate to get logs for.
        
    Returns:
        Formatted string of communication logs.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT * FROM communications 
            WHERE candidate_id = $1 
            ORDER BY sent_at DESC
            """,
            candidate_id
        )
        
        if not rows:
            return "No previous communications found for this candidate."
            
        result = [f"Found {len(rows)} communications:"]
        for row in rows:
            result.append(f"- [{row['sent_at']}] [{row['type'].upper()}] Subject: {row['subject']}")
            
        return "\n".join(result)
