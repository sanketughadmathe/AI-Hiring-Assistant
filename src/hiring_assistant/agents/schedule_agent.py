"""
Schedule Agent definitions using Google Calendar MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset

from hiring_assistant.prompts.schedule_prompt import SCHEDULE_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.interview_tools import (
    check_interviewer_slot_availability,
    create_interview_log,
    get_interviews,
    send_interview_scheduled_candidate_email,
    update_interview_status,
)
from hiring_assistant.tools.candidate_tools import get_candidate, get_pipeline, search_candidates_by_name
from hiring_assistant.mcp_servers.workspace_stdio import google_workspace_stdio_connection

calendar_mcp = MCPToolset(connection_params=google_workspace_stdio_connection())

schedule_agent = Agent(
    name="schedule_agent",
    instruction=SCHEDULE_AGENT_SYSTEM_PROMPT,
    tools=[
        calendar_mcp,
        check_interviewer_slot_availability,
        create_interview_log,
        send_interview_scheduled_candidate_email,
        update_interview_status,
        get_interviews,
        get_candidate,
        get_pipeline,
        search_candidates_by_name
    ],
    model="gemini-2.5-flash"
)
