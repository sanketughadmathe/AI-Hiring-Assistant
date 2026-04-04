"""
Schedule Agent definitions using Google Calendar MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioConnectionParams, StdioServerParameters

from hiring_assistant.prompts.schedule_prompt import SCHEDULE_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.interview_tools import (
    create_interview_log,
    update_interview_status,
    get_interviews
)
from hiring_assistant.tools.candidate_tools import get_candidate, get_pipeline, search_candidates_by_name
from hiring_assistant.config import settings

# Initialize MCP Toolset for Calendar
calendar_mcp = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="python",
            args=["src/hiring_assistant/mcp_servers/google_workspace_server.py"]
        ),
        timeout=15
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
