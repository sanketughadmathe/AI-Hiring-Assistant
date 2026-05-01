import re
import uuid

from googleapiclient.discovery import build

from hiring_assistant.integrations.gmail_client import (
    get_google_workspace_credentials,
    send_gmail_message,
)
from mcp.server.fastmcp import FastMCP


def get_credentials():
    return get_google_workspace_credentials()


def extract_meet_link_from_calendar_event(event: dict) -> str:
    """Best-effort Google Meet URL from Calendar API event resource (for tests and formatting)."""
    cd = event.get("conferenceData") or {}
    points = cd.get("entryPoints") or []
    for ep in points:
        if ep.get("entryPointType") == "video" and ep.get("uri"):
            return str(ep["uri"]).strip()
    for ep in points:
        uri = ep.get("uri")
        if uri:
            return str(uri).strip()
    return ""


app = FastMCP("Google Workspace Server")


def _ensure_tz_offset(dt_str: str) -> str:
    """Append IST offset (+05:30) if the datetime string has no timezone info.
    Prevents the Calendar API from silently rejecting bare datetimes or placing
    events at the wrong wall-clock time."""
    dt_str = dt_str.strip()
    if re.search(r'[+-]\d{2}:\d{2}$|Z$', dt_str):
        return dt_str  # already has tz
    return dt_str + "+05:30"  # default to IST


@app.tool()
def create_calendar_event(
    summary: str,
    description: str,
    start_time: str,
    end_time: str,
    attendees: list[str],
    add_google_meet: bool = True,
) -> str:
    """Create a Google Calendar event. For candidate interviews, keep add_google_meet=true (default) so attendees get a Google Meet link.

    Args:
        summary: Event title
        description: Event description
        start_time: ISO format string e.g., '2026-04-10T15:00:00-07:00'
        end_time: ISO format string e.g., '2026-04-10T16:00:00-07:00'
        attendees: List of email addresses (include the candidate's email)
        add_google_meet: If true (default), attach a Google Meet conference to the event. Do not set false for interviews unless the user explicitly asked for no video link.
    """
    try:
        creds = get_credentials()
    except RuntimeError as exc:
        return f"ERROR: {exc}"
    service = build("calendar", "v3", credentials=creds)

    # Ensure datetimes have a timezone offset — default to IST if missing
    start_time = _ensure_tz_offset(start_time)
    end_time = _ensure_tz_offset(end_time)

    event_body: dict = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_time, "timeZone": "Asia/Kolkata"},
        "end":   {"dateTime": end_time,   "timeZone": "Asia/Kolkata"},
        "attendees": [{"email": email} for email in attendees],
    }

    if add_google_meet:
        event_body["conferenceData"] = {
            "createRequest": {
                "requestId": uuid.uuid4().hex,
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }

    insert_kwargs: dict = {
        "calendarId": "primary",
        "body": event_body,
        "sendUpdates": "all",
    }
    if add_google_meet:
        insert_kwargs["conferenceDataVersion"] = 1

    created = service.events().insert(**insert_kwargs).execute()

    event_id = created.get("id") or ""
    html_link = created.get("htmlLink") or ""
    meet_link = extract_meet_link_from_calendar_event(created)
    meet_line = (
        f"Google Meet: {meet_link}"
        if meet_link
        else "Google Meet: (not available — check Calendar event or Workspace settings)"
    )

    return (
        f"Event ID: {event_id}\n"
        f"Calendar link: {html_link}\n"
        f"{meet_line}\n"
        "Use Event ID for create_interview_log; include the Meet and Calendar links in candidate email."
    )


@app.tool()
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email using Gmail.

    Args:
        to: Recipient email address
        subject: Email subject
        body: Exact Email body
    """
    try:
        return send_gmail_message(to, subject, body)
    except RuntimeError as exc:
        return f"ERROR: {exc}"


if __name__ == "__main__":
    app.run()
