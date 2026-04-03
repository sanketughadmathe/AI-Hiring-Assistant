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

@router.get("/")
async def root():
    """Root endpoint — API overview."""
    return {
        "name": "AI Hiring Assistant API",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": [
            {"method": "GET",  "path": "/health",            "description": "Health check"},
            {"method": "POST", "path": "/run",               "description": "Chat with the AI hiring assistant"},
            {"method": "GET",  "path": "/jobs",              "description": "List all jobs"},
            {"method": "GET",  "path": "/pipeline",          "description": "View the hiring pipeline"},
            {"method": "GET",  "path": "/candidate/{id}",    "description": "Get candidate details"},
        ]
    }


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
        logger.warning(f"Could not explicitly check/create session: {e}")
    
    agent_response = ""
    try:
        async for event in runner.run_async(
            user_id=req.user_id, 
            session_id=req.session_id, 
            new_message=content
        ):
            logger.debug(f"Event type={type(event).__name__}, author={getattr(event, 'author', '?')}")

            # ADK Event objects expose .content (the model's message)
            event_content = getattr(event, "content", None)
            if event_content and hasattr(event_content, "parts") and event_content.parts:
                for part in event_content.parts:
                    text = getattr(part, "text", None)
                    if text:
                        agent_response = text  # take the latest model reply

            # Fallback: some ADK versions use .message
            if not agent_response:
                msg = getattr(event, "message", None)
                if msg and hasattr(msg, "parts") and msg.parts:
                    for part in msg.parts:
                        text = getattr(part, "text", None)
                        if text:
                            agent_response = text

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

    # Last resort: pull from the session history
    if not agent_response:
        try:
            session = await runner.session_service.get_session(
                app_name=runner.app_name,
                user_id=req.user_id,
                session_id=req.session_id
            )
            if session and session.events:
                # Walk backwards to find the last assistant message
                for ev in reversed(session.events):
                    author = getattr(ev, "author", "")
                    ev_content = getattr(ev, "content", None)
                    if author != "user" and ev_content and hasattr(ev_content, "parts"):
                        for part in ev_content.parts:
                            text = getattr(part, "text", None)
                            if text:
                                agent_response = text
                                break
                        if agent_response:
                            break
        except Exception as e:
            logger.warning(f"Could not retrieve session history: {e}")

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
