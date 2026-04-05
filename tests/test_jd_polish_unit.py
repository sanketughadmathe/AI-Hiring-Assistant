"""Unit tests for JD polish payload validation (no network)."""

import pytest
from pydantic import ValidationError

from hiring_assistant.services.jd_polish import JdPolishOutput, normalize_polish_payload


def test_normalize_polish_payload_from_dict():
    d = {
        "title": "Senior Python Engineer",
        "description": "About the role…",
        "requirements": ["Python", "Nice to have: Rust"],
    }
    out = normalize_polish_payload(d)
    assert isinstance(out, JdPolishOutput)
    assert out.title == "Senior Python Engineer"
    assert len(out.requirements) == 2


def test_normalize_polish_payload_rejects_empty_title():
    with pytest.raises(ValidationError):
        normalize_polish_payload({"title": "", "description": "x", "requirements": []})


def test_normalize_polish_payload_invalid_type():
    with pytest.raises(ValueError):
        normalize_polish_payload("not an object")
