"""
Candidate Agent definitions.
"""
from typing import List
from google.adk.agents import Agent


from hiring_assistant.prompts.candidate_prompt import CANDIDATE_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.candidate_tools import (
    add_candidate,
    update_status,
    get_pipeline,
    get_candidate,
    search_candidates_by_name
)
from hiring_assistant.tools.job_tools import list_jobs, get_job
from hiring_assistant.config import settings

# Providing job tools so the candidate agent can look up job_ids.

candidate_agent = Agent(
    name="candidate_agent",
    instruction=CANDIDATE_AGENT_SYSTEM_PROMPT,
    tools=[
        add_candidate, 
        update_status, 
        get_pipeline, 
        get_candidate, 
        search_candidates_by_name,
        list_jobs, 
        get_job
    ],
    model="gemini-2.5-flash"
)
