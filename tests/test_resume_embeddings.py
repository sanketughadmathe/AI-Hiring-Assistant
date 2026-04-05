"""Vector literal helper (no Postgres required)."""

from hiring_assistant.services.resume_embeddings import format_vector_for_pg


def test_format_vector_for_pg():
    assert format_vector_for_pg([0.0, 0.5, 1.0]) == "[0.0,0.5,1.0]"
    assert format_vector_for_pg([-1.0]) == "[-1.0]"
