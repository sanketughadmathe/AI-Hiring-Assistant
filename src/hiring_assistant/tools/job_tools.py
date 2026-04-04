"""
Job-related tools for the Hiring Assistant agents.
These functions interact directly with the AlloyDB/PostgreSQL database to manage Job records.
"""

from typing import Any, List, Optional

from hiring_assistant.db.connection import get_db_pool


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
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO jobs (title, description, requirements)
            VALUES ($1, $2, $3)
            RETURNING job_id
            """,
            title, description, requirements
        )
        return f"Successfully created job '{title}' with ID: {row['job_id']}"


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
    Lists all jobs in the database, optionally filtered by status.
    
    Args:
        status_filter: Optional status to filter by (e.g., 'open', 'closed', 'draft').
        
    Returns:
        A formatted string listing the jobs.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if status_filter:
            rows = await conn.fetch(
                "SELECT job_id, title, status FROM jobs WHERE status = $1 ORDER BY created_at DESC", 
                status_filter
            )
        else:
            rows = await conn.fetch("SELECT job_id, title, status FROM jobs ORDER BY created_at DESC")
            
        if not rows:
            return "No jobs found."
            
        result = [f"Found {len(rows)} jobs:"]
        for row in rows:
            result.append(f"- ID: {row['job_id']} | {row['title']} ({row['status']})")
            
        return "\n".join(result)
