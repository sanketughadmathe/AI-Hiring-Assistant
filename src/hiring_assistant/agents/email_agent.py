"""
Email Agent definitions using Gmail MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset

from hiring_assistant.prompts.email_prompt import EMAIL_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.communication_tools import log_communication, get_communications
from hiring_assistant.tools.candidate_tools import (
    get_candidate,
    search_candidates_by_name,
    update_status,
)
from hiring_assistant.tools.job_tools import get_job
from hiring_assistant.mcp_servers.workspace_stdio import google_workspace_stdio_connection

# Stdio MCP: same venv as API, repo-root cwd (token.json), PYTHONPATH=src for imports
email_mcp = MCPToolset(connection_params=google_workspace_stdio_connection())

email_agent = Agent(
    name="email_agent",
    instruction=EMAIL_AGENT_SYSTEM_PROMPT,
    tools=[
        email_mcp,
        log_communication,
        get_communications,
        get_candidate,
        search_candidates_by_name,
        get_job,
        update_status,
    ],
    model="gemini-2.5-flash"
)
