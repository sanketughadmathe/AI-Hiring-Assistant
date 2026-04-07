import pytest
import asyncpg
import os
import uuid
from dotenv import load_dotenv
from hiring_assistant.tools.job_tools import (
    create_job,
    delete_job_record,
    get_job,
    update_job,
    list_jobs,
)

load_dotenv()

# We need an event loop for async tests
pytestmark = pytest.mark.asyncio

async def test_create_and_get_job():
    """Test full cycle: create a job, retrieve it, list it, and update it."""
    # 1. Create Job
    title = f"Test Software Engineer {uuid.uuid4().hex[:8]}"
    create_result = await create_job(
        title=title,
        description="Write some tests",
        requirements=["pytest", "asyncio"]
    )
    
    assert "Successfully created job" in create_result
    
    # Extract ID from success message string (may include bias note on following lines)
    tail = create_result.split("ID: ")[-1].strip()
    job_id = tail.split()[0]
    assert len(job_id) == 36  # UUID format length
    
    # 2. Get Job
    get_result = await get_job(job_id)
    assert job_id in get_result
    assert title in get_result
    assert "Write some tests" in get_result
    assert "pytest" in get_result
    
    # 3. Update Job
    update_result = await update_job(
        job_id=job_id,
        title=title + " Updated",
        status="closed"
    )
    assert "Successfully updated job" in update_result
    
    # 4. Verify Update
    updated_get = await get_job(job_id)
    assert title + " Updated" in updated_get
    assert "closed" in updated_get
    
    # 5. List Jobs
    list_result = await list_jobs()
    assert "Found" in list_result
    assert title + " Updated" in list_result

    assert await delete_job_record(job_id) is True
