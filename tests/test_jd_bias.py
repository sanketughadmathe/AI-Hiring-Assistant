"""Unit tests for JD bias JSON normalization (no Gemini)."""

from hiring_assistant.services.jd_bias import (
    JdBiasResult,
    build_jd_text,
    neutral_bias_result,
    _normalize_bias_payload,
)


def test_build_jd_text_includes_title_description_requirements():
    t = build_jd_text(
        "Engineer",
        "Build APIs.\n\nShip fast.",
        ["Python", "Nice to have: Go"],
    )
    assert "Title: Engineer" in t
    assert "Build APIs" in t
    assert "Python" in t
    assert "Nice to have: Go" in t


def test_normalize_bias_payload_from_dict():
    raw = {
        "bias_detected": True,
        "bias_score": 42,
        "flags": [
            {
                "phrase": "rockstar",
                "category": "gender",
                "reason": "Male-coded.",
                "suggestion": "skilled",
            }
        ],
        "summary": "Some bias.",
    }
    out = _normalize_bias_payload(raw)
    assert isinstance(out, JdBiasResult)
    assert out.bias_detected is True
    assert out.bias_score == 42
    assert len(out.flags) == 1
    assert out.flags[0].phrase == "rockstar"
    assert out.flags[0].category == "gender"


def test_category_invalid_maps_to_exclusionary():
    raw = {
        "bias_detected": False,
        "bias_score": 0,
        "flags": [{"phrase": "x", "category": "unknown", "reason": "r", "suggestion": "s"}],
        "summary": "ok",
    }
    out = _normalize_bias_payload(raw)
    assert out.flags[0].category == "exclusionary"


def test_neutral_bias_result():
    n = neutral_bias_result("skipped")
    assert n.bias_detected is False
    assert n.bias_score == 0
    assert n.flags == []
