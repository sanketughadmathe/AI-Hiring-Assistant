"""
Email Agent definitions using Gmail MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, SseConnectionParams

from hiring_assistant.prompts.email_prompt import EMAIL_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.communication_tools import log_communication, get_communications
from hiring_assistant.tools.candidate_tools import get_candidate, search_candidates_by_name
from hiring_assistant.config import settings

# Initialize MCP Toolset for Gmail
email_mcp = MCPToolset(
    connection_params=SseConnectionParams(
        url=settings.gmail_mcp_url,
        timeout=15,
        sse_read_timeout=60
    )
)

email_agent = Agent(
    name="email_agent",
    instruction=EMAIL_AGENT_SYSTEM_PROMPT,
    tools=[
        email_mcp,
        log_communication,
        get_communications,
        get_candidate,
        search_candidates_by_name
    ],
    model="gemini-2.5-flash"
)
