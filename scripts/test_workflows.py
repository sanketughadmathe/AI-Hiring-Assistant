"""
End-to-End System Integration Test Script.
Runs against the local FastAPI server to verify the multi-turn capabilities
and tool usage of the Google ADK Primary Agent.

Ensure you have your FastAPI server running (`uv run uvicorn hiring_assistant.main:app`), and your
GOOGLE_API_KEY inside your .env file.
"""

import httpx
import asyncio
import uuid
import sys

BASE_URL = "http://localhost:8000"

async def run_workflow(session_id: str):
    async with httpx.AsyncClient(timeout=120.0) as client:
        print(f"--- Starting E2E System Test --- (Session: {session_id})\n")
        
        # Helper function to send requests
        async def ask_agent(prompt: str):
            print(f"> USER: {prompt}")
            try:
                response = await client.post(
                    f"{BASE_URL}/run",
                    json={
                        "message": prompt,
                        "session_id": session_id,
                        "user_id": "test_user"
                    }
                )
                response.raise_for_status()
                reply = response.json().get("response", "")
                print(f"< AGENT: {reply}\n")
                return reply
            except Exception as e:
                print(f"[!] Request failed: {e}")
                sys.exit(1)

        # 1. Test JD Agent Workflow
        print("--- Testing JD Agent Delegation ---")
        await ask_agent(
            "Create and save a job posting for Senior Python Engineer (FastAPI, PostgreSQL). "
            "Include concrete stack and responsibilities; persist with create_job when done."
        )
        
        # 2. Test Candidate Agent Workflow
        print("--- Testing Candidate Agent Delegation ---")
        await ask_agent("Please add a new candidate named Priya Sharma. Her email is priya@example.com and phone is 555-0101. She is applying for that Senior Python Engineer role you just made.")
        
        # 3. Test Pipeline Retrieval
        print("--- Testing Pipeline Display ---")
        await ask_agent("Show me the current hiring pipeline across all jobs.")
        
        print("--- Testing Schedule Agent (MCP) ---")
        print("Note: The following workflow requires your Google Maps/Calendar/Gmail MCPs to be active.")
        await ask_agent("Schedule a 45 minute interview with Priya Sharma for tomorrow at 2 PM. My email (interviewer) is your_email@example.com.")

        print("--- System Test Completed Successfully ---")

if __name__ == "__main__":
    session_id = uuid.uuid4().hex
    try:
        asyncio.run(run_workflow(session_id))
    except KeyboardInterrupt:
        print("Test cancelled.")
