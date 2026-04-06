"""screening_detail_for_api shape for GET /candidates JSON."""

from hiring_assistant.services.candidate_screening import screening_detail_for_api


def test_screening_detail_for_api_maps_weights():
    full = {
        "score": 84.0,
        "decision": "SHORTLIST",
        "skill_match": 0.91,
        "experience_match": 0.78,
        "project_match": 0.65,
        "semantic_match": 0.82,
        "reasoning": "Strong Python overlap.",
        "strengths": ["Python", "APIs"],
        "missing_skills": ["Kafka"],
        "risk_flags": [],
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    out = screening_detail_for_api(full)
    assert out["score"] == 84.0
    assert out["decision"] == "SHORTLIST"
    assert out["skill_match"] == 0.91
    assert set(out["score_weights"].keys()) == {
        "skill_match",
        "experience_match",
        "project_match",
        "semantic_match",
    }
    assert out["score_weights"]["skill_match"] == 0.40
    assert out["strengths"] == ["Python", "APIs"]
