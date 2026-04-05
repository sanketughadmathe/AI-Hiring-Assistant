"""Unit tests for deterministic screening math (no DB, no API)."""

from hiring_assistant.services.candidate_screening import (
    decision_from_score,
    final_score_from_components,
)
from hiring_assistant.services.resume_embeddings import (
    chunk_text,
    cosine_similarity_from_distance,
    semantic_match_from_similarities,
)


def test_decision_thresholds():
    assert decision_from_score(75) == "SHORTLIST"
    assert decision_from_score(74.9) == "MAYBE"
    assert decision_from_score(50) == "MAYBE"
    assert decision_from_score(49.9) == "REJECT"


def test_final_score_blend():
    # skill 0.4, exp 0.25, proj 0.15, sem 0.2 — all 1.0 → 100
    assert final_score_from_components(1, 1, 1, 1) == 100.0
    # all zeros → 0
    assert final_score_from_components(0, 0, 0, 0) == 0.0
    # mixed
    s = final_score_from_components(1.0, 0.0, 0.0, 0.0)
    assert s == 40.0
    s2 = final_score_from_components(0.0, 0.0, 0.0, 1.0)
    assert s2 == 20.0


def test_semantic_match_from_similarities():
    assert semantic_match_from_similarities([]) == 0.0
    assert semantic_match_from_similarities([0.8]) == 0.8
    assert semantic_match_from_similarities([0.9, 0.5, 0.7, 0.2]) == 0.7  # top3 mean


def test_cosine_similarity_from_distance_clamped():
    assert cosine_similarity_from_distance(0.0) == 1.0
    assert cosine_similarity_from_distance(1.0) == 0.0
    assert cosine_similarity_from_distance(-0.5) == 1.0
    assert cosine_similarity_from_distance(2.0) == 0.0


def test_chunk_text_splits_and_overlap():
    t = "x" * 100
    parts = chunk_text(t, max_chars=30, overlap=10)
    assert len(parts) >= 2
    assert all(len(p) <= 30 for p in parts)


def test_chunk_text_empty():
    assert chunk_text("") == []
    assert chunk_text("   ") == []
