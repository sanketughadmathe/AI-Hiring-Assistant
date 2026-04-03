"""
FastAPI Routes for the Hiring Assistant.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any, List

from google.genai import types

from hiring_assistant.tools.job_tools import list_jobs, get_job
from hiring_assistant.tools.candidate_tools import get_pipeline, get_candidate

import logging

logger = logging.getLogger(__name__)

router = APIRouter()

# -----------------
# Request Models
# -----------------
class RunRequest(BaseModel):
    message: str
    session_id: str
    user_id: Optional[str] = "default_user"

class RunResponse(BaseModel):
    response: str
    session_id: str

# -----------------
# Endpoints
# -----------------

@router.get("/health")
async def health_check():
    """Simple health check endpoint."""
    return {"status": "healthy"}


@router.post("/run", response_model=RunResponse)
async def run_agent(req: RunRequest):
    """
    Main endpoint to interact with the Primary Agent.
    Maintains conversional state via the session_id.
    """
    # Import from main locally to avoid circular dependencies
    from hiring_assistant.main import runner

    if not runner:
        raise HTTPException(status_code=500, detail="ADK Runner not initialized.")

    # Wrap incoming message
    content = types.Content(role='user', parts=[types.Part.from_text(text=req.message)])
    
    # Ensure session exists or create it
    try:
        session = await runner.session_service.get_session(
            app_name=runner.app_name,
            user_id=req.user_id,
            session_id=req.session_id
        )
        if not session:
            await runner.session_service.create_session(
                app_name=runner.app_name,
                user_id=req.user_id,
                session_id=req.session_id
            )
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"FAILED TO CREATE SESSION: {e}")
        logger.warning(f"Could not explicitly check/create session: {e}")
        
    print(f"Running agent with Session ID: {req.session_id}")
    agent_response = ""
    try:
        # We iterate over the AsyncGenerator to exhaust it and collect output
        async for event in runner.run_async(
            user_id=req.user_id, 
            session_id=req.session_id, 
            new_message=content
        ):
            # Check if this event contains the model's text response
            if hasattr(event, "message") and event.message and event.message.parts:
                for part in event.message.parts:
                    if part.text:
                        agent_response += part.text
                        
            # Depending on ADK version, events may have 'text' attribute
            elif hasattr(event, "text") and event.text:
                agent_response += event.text
                
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

    # If the response array is empty (handled internally alone or failed), return fallback
    if not agent_response:
        agent_response = "The agent completed the action but did not return a textual response."
        
    return RunResponse(
        response=agent_response,
        session_id=req.session_id
    )


@router.get("/pipeline")
async def get_hiring_pipeline(job_id: Optional[str] = None):
    """
    Returns the current hiring pipeline, either globally or filtered by job.
    """
    try:
        result = await get_pipeline(job_id)
        return {"pipeline": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/jobs")
async def get_all_jobs(status: Optional[str] = None):
    """
    Lists jobs from the database.
    """
    try:
        result = await list_jobs(status)
        return {"jobs": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/candidate/{candidate_id}")
async def get_candidate_details(candidate_id: str):
    """
    Gets full details for a specific candidate.
    """
    try:
        result = await get_candidate(candidate_id)
        return {"candidate": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
