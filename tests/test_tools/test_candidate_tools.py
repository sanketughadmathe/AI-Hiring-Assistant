import re
import pytest
import uuid
from typing import Optional
from hiring_assistant.tools.job_tools import create_job, delete_job_record
from hiring_assistant.tools.candidate_tools import (
    add_candidate,
    delete_candidate_record,
    update_status,
    get_pipeline,
    get_candidate,
)

pytestmark = pytest.mark.asyncio

async def test_candidate_lifecycle():
    job_id: Optional[str] = None
    candidate_id: Optional[str] = None
    try:
        # 1. Create a dummy job to attach candidate to
        job_res = await create_job(
            title="Candidate Test Role",
            description="test",
            requirements=["test"],
        )
        job_id = job_res.split("ID: ")[-1].strip()

        # 2. Add Candidate
        email = f"test_{uuid.uuid4().hex[:6]}@gmail.com"
        add_res = await add_candidate(
            name="Test Candidate",
            email=email,
            phone="+15551234567",
            job_id=job_id,
        )
        assert "Successfully added candidate" in add_res
        m = re.search(
            r"with ID:\s*([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
            add_res,
            re.I,
        )
        assert m, add_res
        candidate_id = m.group(1)

        # 3. Get Pipeline
        pipeline_res = await get_pipeline(job_id=job_id)
        assert "Test Candidate" in pipeline_res
        assert "Applied" in pipeline_res

        # 4. Get Candidate Details
        get_res = await get_candidate(candidate_id)
        assert "Test Candidate" in get_res
        assert email in get_res
        assert "Applied" in get_res

        # 5. Update Status
        update_res = await update_status(candidate_id, new_status="Screening")
        assert "Successfully updated status" in update_res

        # 6. Verify Updated Status
        updated_res = await get_candidate(candidate_id)
        assert "Screening" in updated_res

        assert await delete_candidate_record(candidate_id) is True
        candidate_id = None
        assert await delete_job_record(job_id) is True
        job_id = None
    finally:
        if candidate_id:
            await delete_candidate_record(candidate_id)
        if job_id:
            await delete_job_record(job_id)
