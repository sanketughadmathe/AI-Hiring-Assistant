"""
Schedule Agent definitions using Google Calendar MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, SseConnectionParams

from hiring_assistant.prompts.schedule_prompt import SCHEDULE_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.interview_tools import (
    create_interview_log,
    update_interview_status,
    get_interviews
)
from hiring_assistant.tools.candidate_tools import get_candidate, get_pipeline, search_candidates_by_name
from hiring_assistant.config import settings

# Initialize MCP Toolset for Calendar
# Since settings.calendar_mcp_url points to 'https://gcal.mcp.claude.com/mcp'
# This establishes an SSE connection.
calendar_mcp = MCPToolset(
    connection_params=SseConnectionParams(
        url=settings.calendar_mcp_url,
        timeout=15,
        sse_read_timeout=60
    )
)

schedule_agent = Agent(
    name="schedule_agent",
    instruction=SCHEDULE_AGENT_SYSTEM_PROMPT,
    tools=[
        calendar_mcp,
        create_interview_log,
        update_interview_status,
        get_interviews,
        get_candidate,
        get_pipeline,
        search_candidates_by_name
    ],
    model="gemini-2.5-flash"
)
