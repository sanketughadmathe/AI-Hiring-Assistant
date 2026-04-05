"""
Screening agent: ranked shortlist and resume vector search.
"""

from google.adk.agents import Agent

from hiring_assistant.prompts.screening_prompt import SCREENING_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.screening_tools import (
    rank_candidates_for_job,
    screen_all_candidates_for_job,
    screen_candidate_for_job,
    semantic_search_candidates_for_job,
)
from hiring_assistant.tools.job_tools import get_job
from hiring_assistant.tools.candidate_tools import get_candidate

screening_agent = Agent(
    name="screening_agent",
    instruction=SCREENING_AGENT_SYSTEM_PROMPT,
    tools=[
        screen_candidate_for_job,
        screen_all_candidates_for_job,
        rank_candidates_for_job,
        semantic_search_candidates_for_job,
        get_job,
        get_candidate,
    ],
    model="gemini-2.5-flash",
)
