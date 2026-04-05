"""
JD Agent definitions.
"""
from typing import List
from google.adk.agents import Agent


from hiring_assistant.prompts.jd_prompt import JD_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.job_tools import (
    create_job,
    get_job,
    update_job,
    list_jobs,
    match_job_for_update,
)
from hiring_assistant.config import settings

# In order to let ADK parse the functions as tools properly, we can either pass them directly
# if ADK supports native callables, or use @tool if needed. For now we will try passing directly.

jd_agent = Agent(
    name="jd_agent",
    instruction=JD_AGENT_SYSTEM_PROMPT,
    tools=[create_job, get_job, update_job, list_jobs, match_job_for_update],
    model="gemini-2.5-flash"
)
