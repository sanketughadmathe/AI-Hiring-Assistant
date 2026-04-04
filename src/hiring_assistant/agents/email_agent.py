"""
Email Agent definitions using Gmail MCP Server.
"""
from google.adk.agents import Agent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioConnectionParams, StdioServerParameters

from hiring_assistant.prompts.email_prompt import EMAIL_AGENT_SYSTEM_PROMPT
from hiring_assistant.tools.communication_tools import log_communication, get_communications
from hiring_assistant.tools.candidate_tools import get_candidate, search_candidates_by_name
from hiring_assistant.config import settings

# Initialize MCP Toolset for Gmail
email_mcp = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="python",
            args=["src/hiring_assistant/mcp_servers/google_workspace_server.py"]
        ),
        timeout=15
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
