"""
Primary Agent / Orchestrator definition.
"""
from google.adk.agents import Agent

from hiring_assistant.prompts.primary_prompt import PRIMARY_AGENT_SYSTEM_PROMPT
from hiring_assistant.agents.jd_agent import jd_agent
from hiring_assistant.agents.candidate_agent import candidate_agent
from hiring_assistant.agents.schedule_agent import schedule_agent
from hiring_assistant.agents.email_agent import email_agent
from hiring_assistant.agents.screening_agent import screening_agent

primary_agent = Agent(
    name="primary_agent",
    instruction=PRIMARY_AGENT_SYSTEM_PROMPT,
    sub_agents=[
        jd_agent,
        candidate_agent,
        screening_agent,
        schedule_agent,
        email_agent
    ],
    model="gemini-2.5-flash"
)
