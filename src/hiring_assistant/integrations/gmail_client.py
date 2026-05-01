"""
Shared Gmail send + OAuth credentials for the API and MCP server.
Uses token.json / credentials.json in the process working directory (project root).
"""

from __future__ import annotations

import base64
import logging
import os
from email.message import EmailMessage
from typing import Optional

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

_INVALID_GRANT_MESSAGE = (
    "Google OAuth token has expired or been revoked (invalid_grant). "
    "The app's Google Calendar and Gmail access needs to be re-authorized. "
    "An admin must: (1) delete token.json from the server, "
    "(2) run the OAuth flow locally to generate a new token.json, "
    "and (3) rebuild and redeploy the Docker image. "
    "Until then, interview scheduling and email sending are unavailable."
)

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.send",
]


def get_google_workspace_credentials() -> Credentials:
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as exc:
                # Covers invalid_grant (revoked/expired refresh token).
                # Remove the stale token so the next local run triggers the OAuth flow.
                if os.path.exists("token.json"):
                    os.remove("token.json")
                    logger.error("Removed stale token.json after invalid_grant error.")
                raise RuntimeError(_INVALID_GRANT_MESSAGE) from exc
        else:
            if not os.path.exists("credentials.json"):
                raise FileNotFoundError("credentials.json not found for Google Workspace Auth")
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return creds


def send_gmail_message(to: str, subject: str, body: str, html_body: Optional[str] = None) -> str:
    """Send an email via Gmail API. Supports optional HTML content."""
    creds = get_google_workspace_credentials()
    service = build("gmail", "v1", credentials=creds)

    message = EmailMessage()
    message.set_content(body)
    if html_body:
        message.add_alternative(html_body, subtype="html")
        
    message["To"] = to
    message["From"] = "me"
    message["Subject"] = subject

    encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
    create_message = {"raw": encoded_message}

    sent_message = service.users().messages().send(userId="me", body=create_message).execute()
    return f"Message sent. Message Id: {sent_message['id']}"
