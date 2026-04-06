"""Pure helpers for screening → pipeline mapping (no DB)."""

from hiring_assistant.services.candidate_screening import (
    map_screening_decision_to_pipeline_status,
    should_skip_pipeline_autoupdate_for_current_status,
)


def test_map_shortlist_to_interview_maybe_to_screening():
    assert map_screening_decision_to_pipeline_status("SHORTLIST") == "Interview"
    assert map_screening_decision_to_pipeline_status("maybe") == "Screening"


def test_map_reject():
    assert map_screening_decision_to_pipeline_status("REJECT") == "Rejected"


def test_map_unknown():
    assert map_screening_decision_to_pipeline_status("") is None
    assert map_screening_decision_to_pipeline_status("FOO") is None


def test_map_strips_whitespace():
    assert map_screening_decision_to_pipeline_status("  SHORTLIST  ") == "Interview"


def test_skip_late_stage():
    assert should_skip_pipeline_autoupdate_for_current_status("Interview") is True
    assert should_skip_pipeline_autoupdate_for_current_status("Offer") is True
    assert should_skip_pipeline_autoupdate_for_current_status("Hired") is True


def test_no_skip_early_stage():
    assert should_skip_pipeline_autoupdate_for_current_status("Applied") is False
    assert should_skip_pipeline_autoupdate_for_current_status("Screening") is False
    assert should_skip_pipeline_autoupdate_for_current_status("Rejected") is False


def test_skip_empty_status():
    assert should_skip_pipeline_autoupdate_for_current_status(None) is True
    assert should_skip_pipeline_autoupdate_for_current_status("") is True
