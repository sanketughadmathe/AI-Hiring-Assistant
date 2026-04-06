"""Unit tests for pipeline status email bodies (no DB, no Gmail)."""

from hiring_assistant.tools.candidate_tools import _status_change_email


def test_screening_email_includes_jd_block_when_provided():
    comm_type, subject, body = _status_change_email(
        "Alice",
        "Backend Engineer",
        "Screening",
        job_description="Build APIs with FastAPI.",
        job_requirements=["Python", "PostgreSQL"],
    )
    assert comm_type == "follow_up"
    assert "Update on your application" in subject
    assert "under review by our team" in body
    assert "\n\n--- Job description ---\n" in body
    assert "Build APIs with FastAPI." in body
    assert "Key requirements:" in body
    assert "- Python" in body
    assert "- PostgreSQL" in body
    assert "Best regards" in body


def test_screening_email_includes_placeholder_when_description_empty():
    _, _, body = _status_change_email(
        "Bob",
        "Data Engineer",
        "Screening",
        job_description="",
        job_requirements=None,
    )
    assert "under review" in body
    assert "--- Job description ---" in body
    assert "detailed description is on file" in body
