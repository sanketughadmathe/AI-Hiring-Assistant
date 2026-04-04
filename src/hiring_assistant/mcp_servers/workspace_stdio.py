"""
Stdio MCP connection for the local Google Workspace (Gmail + Calendar) server.

ADK's default subprocess env only inherits PATH/HOME — not PYTHONPATH or the venv.
Using sys.executable, repo-root cwd, and PYTHONPATH=src fixes import and token.json paths.
"""

from __future__ import annotations

import sys
from pathlib import Path

from google.adk.tools.mcp_tool.mcp_toolset import StdioConnectionParams, StdioServerParameters
from mcp.client.stdio import get_default_environment

# src/hiring_assistant/mcp_servers/workspace_stdio.py -> parents[3] = AI-Hiring-Assistant root
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SRC = _PROJECT_ROOT / "src"
_WORKSPACE_SERVER = (
    _PROJECT_ROOT / "src" / "hiring_assistant" / "mcp_servers" / "google_workspace_server.py"
)


def google_workspace_stdio_connection(timeout: float = 60.0) -> StdioConnectionParams:
    env = {
        **get_default_environment(),
        "PYTHONPATH": str(_SRC),
    }
    return StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[str(_WORKSPACE_SERVER)],
            cwd=str(_PROJECT_ROOT),
            env=env,
        ),
        timeout=timeout,
    )
