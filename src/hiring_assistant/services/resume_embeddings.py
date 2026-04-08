"""
Chunk resume text, embed via Google GenAI, store in Postgres (pgvector), and retrieve by job query.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import asyncpg
from google import genai
from google.genai import types

from hiring_assistant.config import settings
from hiring_assistant.db.connection import get_db_pool

logger = logging.getLogger(__name__)

# Cosine distance from pgvector with normalized embeddings ≈ 1 - cosine_similarity.
def cosine_similarity_from_distance(distance: float) -> float:
    sim = 1.0 - float(distance)
    if sim < 0.0:
        return 0.0
    if sim > 1.0:
        return 1.0
    return sim


def semantic_match_from_similarities(similarities: list[float]) -> float:
    """
    Map top chunk cosine similarities (already in [0,1]) to a single semantic score.
    Uses the mean of up to the top 3 values.
    """
    if not similarities:
        return 0.0
    top = sorted(similarities, reverse=True)[:3]
    return round(sum(top) / len(top), 3)


def chunk_text(
    text: str,
    *,
    max_chars: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """Split plain text into overlapping character windows (token-agnostic)."""
    max_chars = max_chars or settings.screening_chunk_chars
    overlap = overlap or settings.screening_chunk_overlap
    raw = (text or "").strip()
    if not raw:
        return []
    # Collapse excessive whitespace for cleaner chunks
    raw = re.sub(r"\s+", " ", raw)
    if len(raw) <= max_chars:
        return [raw]

    chunks: list[str] = []
    step = max(1, max_chars - overlap)
    i = 0
    while i < len(raw):
        piece = raw[i : i + max_chars].strip()
        if piece:
            chunks.append(piece)
        i += step
    return chunks


def format_vector_for_pg(values: list[float]) -> str:
    """Literal accepted by Postgres `::vector` cast."""
    return "[" + ",".join(str(float(x)) for x in values) + "]"


async def _embed_batch(client: genai.Client, texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    key = (settings.google_api_key or "").strip()
    # On Google Cloud, genai.Client can use the service account if api_key is None.

    try:
        resp = await client.aio.models.embed_content(
            model=settings.embedding_model,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_DOCUMENT",
                output_dimensionality=settings.embedding_dimensions,
            ),
        )
    except Exception as e:
        logger.exception("_embed_batch API error (model=%s)", settings.embedding_model)
        raise ValueError(
            f"Embedding API failed: {e}. "
            "Confirm GOOGLE_API_KEY; use EMBEDDING_MODEL=gemini-embedding-001 and "
            f"EMBEDDING_DIMENSIONS={settings.embedding_dimensions} matching Postgres vector(dim)."
        ) from e
    embeddings = getattr(resp, "embeddings", None) or []
    out: list[list[float]] = []
    for emb in embeddings:
        vals = getattr(emb, "values", None)
        if not vals:
            raise ValueError("Embedding response missing values.")
        out.append([float(x) for x in vals])
    if len(out) != len(texts):
        raise ValueError(f"Expected {len(texts)} embeddings, got {len(out)}.")
    return out


async def embed_query_text(text: str) -> list[float]:
    """Single query embedding (job text) for retrieval."""
    key = (settings.google_api_key or "").strip()
    # If key is empty, Client attempts to use Vertex AI settings + ADC.
    client = genai.Client(
        api_key=key or None,
        project=settings.gcp_project_id or None,
        location=settings.gcp_region or None,
    )
    try:
        resp = await client.aio.models.embed_content(
            model=settings.embedding_model,
            contents=[text.strip()],
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=settings.embedding_dimensions,
            ),
        )
    except Exception as e:
        logger.exception("embed_query_text API error (model=%s)", settings.embedding_model)
        raise ValueError(
            f"Embedding API failed: {e}. "
            "Confirm GOOGLE_API_KEY, set EMBEDDING_MODEL=gemini-embedding-001 if needed, "
            f"and EMBEDDING_DIMENSIONS={settings.embedding_dimensions} to match Postgres vector(dim)."
        ) from e
    embeddings = getattr(resp, "embeddings", None) or []
    if not embeddings:
        raise ValueError("Query embedding empty.")
    vals = getattr(embeddings[0], "values", None)
    if not vals:
        raise ValueError("Query embedding missing values.")
    vec = [float(x) for x in vals]
    if len(vec) != settings.embedding_dimensions:
        raise ValueError(
            f"Embedding length {len(vec)} != EMBEDDING_DIMENSIONS {settings.embedding_dimensions}; "
            "fix config or re-run migration 002 with matching vector(dim)."
        )
    return vec


async def reindex_candidate_resume(candidate_id: str) -> None:
    """
    Replace all chunks for a candidate from ``resume_text`` or ``notes``.
    No-op when there is no textual content.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                SELECT resume_text, notes
                FROM candidates
                WHERE candidate_id = $1::uuid
                """,
                candidate_id,
            )
        except asyncpg.exceptions.UndefinedColumnError:
            row = await conn.fetchrow(
                """
                SELECT notes
                FROM candidates
                WHERE candidate_id = $1::uuid
                """,
                candidate_id,
            )
        if not row:
            logger.warning("reindex_candidate_resume: candidate %s not found", candidate_id)
            return

        rt = row["resume_text"] if "resume_text" in row else None
        body = (rt or "").strip() or (row["notes"] or "").strip()
        try:
            await conn.execute(
                "DELETE FROM resume_chunks WHERE candidate_id = $1::uuid",
                candidate_id,
            )
        except asyncpg.exceptions.UndefinedTableError:
            logger.warning(
                "reindex_candidate_resume: resume_chunks missing; "
                "use Postgres with pgvector or run migration 003."
            )
            return
        if not body:
            return

        pieces = chunk_text(body)
        if not pieces:
            return

        key = (settings.google_api_key or "").strip()
        # If key is empty, Client attempts to use Vertex AI settings + ADC.
        client = genai.Client(
            api_key=key or None,
            project=settings.gcp_project_id or None,
            location=settings.gcp_region or None,
        )
        batch_size = 16
        for start in range(0, len(pieces), batch_size):
            batch = pieces[start : start + batch_size]
            vectors = await _embed_batch(client, batch)
            for idx, (content, vec) in enumerate(zip(batch, vectors, strict=True)):
                global_idx = start + idx
                if len(vec) != settings.embedding_dimensions:
                    raise ValueError(
                        f"Embedding dim {len(vec)} != {settings.embedding_dimensions}"
                    )
                await conn.execute(
                    """
                    INSERT INTO resume_chunks (candidate_id, chunk_index, content, embedding)
                    VALUES ($1::uuid, $2, $3, $4::vector)
                    """,
                    candidate_id,
                    global_idx,
                    content,
                    format_vector_for_pg(vec),
                )


async def retrieve_top_chunks(
    candidate_id: str,
    query_embedding: list[float],
    k: int,
) -> list[tuple[str, float]]:
    """
    Return (chunk_text, cosine_similarity) for the top-k chunks by cosine distance.
    On missing schema/extension, returns [].
    """
    if not query_embedding:
        return []
    pool = await get_db_pool()
    vec_lit = format_vector_for_pg(query_embedding)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT content, embedding <=> $1::vector AS dist
                FROM resume_chunks
                WHERE candidate_id = $2::uuid
                ORDER BY embedding <=> $1::vector
                LIMIT $3
                """,
                vec_lit,
                candidate_id,
                k,
            )
    except asyncpg.exceptions.UndefinedTableError:
        logger.warning("retrieve_top_chunks: resume_chunks missing (run migrations).")
        return []
    except asyncpg.exceptions.PostgresError as e:
        logger.warning("retrieve_top_chunks failed: %s", e)
        return []

    out: list[tuple[str, float]] = []
    for row in rows:
        dist = float(row["dist"])
        out.append((row["content"], cosine_similarity_from_distance(dist)))
    return out


async def semantic_rank_candidates_for_job(
    job_id: str,
    query_embedding: list[float],
    top_n: int,
) -> list[tuple[str, float]]:
    """
    Best chunk match per candidate (cosine distance), ordered best-first.
    Returns (candidate_id, best_cosine_similarity).
    """
    if not query_embedding:
        return []
    pool = await get_db_pool()
    vec_lit = format_vector_for_pg(query_embedding)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT candidate_id, MIN(embedding <=> $1::vector) AS best_dist
                FROM resume_chunks rc
                INNER JOIN candidates c ON c.candidate_id = rc.candidate_id
                WHERE c.job_id = $2::uuid
                GROUP BY candidate_id
                ORDER BY best_dist ASC
                LIMIT $3
                """,
                vec_lit,
                job_id,
                top_n,
            )
    except asyncpg.exceptions.UndefinedTableError:
        return []
    except asyncpg.exceptions.PostgresError as e:
        logger.warning("semantic_rank_candidates_for_job failed: %s", e)
        return []

    ranked: list[tuple[str, float]] = []
    for row in rows:
        sim = cosine_similarity_from_distance(float(row["best_dist"]))
        ranked.append((str(row["candidate_id"]), sim))
    return ranked
