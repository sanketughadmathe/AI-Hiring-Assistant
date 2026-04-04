import os
from typing import List
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from mcp.server.fastmcp import FastMCP

# Define SCOPES
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.send"
]

def get_credentials():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("credentials.json"):
                raise FileNotFoundError("credentials.json not found for Google Workspace Auth")
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return creds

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
    import base64
    from email.message import EmailMessage
    
    creds = get_credentials()
    service = build("gmail", "v1", credentials=creds)
    
    message = EmailMessage()
    message.set_content(body)
    message["To"] = to
    message["From"] = "me"
    message["Subject"] = subject
    
    encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
    
    create_message = {"raw": encoded_message}
    
    sent_message = service.users().messages().send(userId="me", body=create_message).execute()
    return f"Message sent. Message Id: {sent_message['id']}"

if __name__ == "__main__":
    app.run()
