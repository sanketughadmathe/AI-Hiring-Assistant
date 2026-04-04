from googleapiclient.discovery import build

from hiring_assistant.integrations.gmail_client import (
    get_google_workspace_credentials,
    send_gmail_message,
)
from mcp.server.fastmcp import FastMCP


def get_credentials():
    return get_google_workspace_credentials()


app = FastMCP("Google Workspace Server")


@app.tool()
def create_calendar_event(summary: str, description: str, start_time: str, end_time: str, attendees: list[str]) -> str:
    """Create a Google Calendar event.

    Args:
        summary: Event title
        description: Event description
        start_time: ISO format string e.g., '2026-04-10T15:00:00-07:00'
        end_time: ISO format string e.g., '2026-04-10T16:00:00-07:00'
        attendees: List of email addresses
    """
    creds = get_credentials()
    service = build("calendar", "v3", credentials=creds)

    event = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_time},
        "end": {"dateTime": end_time},
        "attendees": [{"email": email} for email in attendees],
    }

    event = service.events().insert(calendarId="primary", sendUpdates="all", body=event).execute()
    return f"Event created: {event.get('htmlLink')}"


@app.tool()
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email using Gmail.

    Args:
        to: Recipient email address
        subject: Email subject
        body: Exact Email body
    """
    return send_gmail_message(to, subject, body)


if __name__ == "__main__":
    app.run()
