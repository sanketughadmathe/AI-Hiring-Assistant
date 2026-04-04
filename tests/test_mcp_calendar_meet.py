"""
Unit tests for Calendar Meet URL extraction.

Manual checklist (after deploying credentials):
- Schedule an interview via the chat UI; confirm the Calendar event has Google Meet.
- Confirm the candidate receives an email with Meet + calendar links and can reply.
- Confirm a row exists in `communications` with type `interview_invite` for that candidate.
"""

from hiring_assistant.mcp_servers.google_workspace_server import (
    extract_meet_link_from_calendar_event,
)


def test_extract_meet_link_prefers_video_entry_point():
    event = {
        "conferenceData": {
            "entryPoints": [
                {"entryPointType": "more", "uri": "https://meet.google.com/xxx"},
                {"entryPointType": "video", "uri": "https://meet.google.com/yyy"},
            ]
        }
    }
    assert extract_meet_link_from_calendar_event(event) == "https://meet.google.com/yyy"


def test_extract_meet_link_falls_back_to_first_http_uri():
    event = {
        "conferenceData": {
            "entryPoints": [
                {"entryPointType": "more", "uri": "https://meet.google.com/zzz"},
            ]
        }
    }
    assert extract_meet_link_from_calendar_event(event) == "https://meet.google.com/zzz"


def test_extract_meet_link_empty_when_missing():
    assert extract_meet_link_from_calendar_event({}) == ""
    assert extract_meet_link_from_calendar_event({"conferenceData": {}}) == ""
