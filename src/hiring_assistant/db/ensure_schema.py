"""
Apply migrations 002 + 003 idempotently at pool init.

002: resume_text + candidate_screenings (any Postgres).
003: pgvector + resume_chunks (requires Postgres with the vector extension, e.g. pgvector image).

Without 002, PDF PATCH fails; without 003, background reindex after PDF upload fails.
"""

from __future__ import annotations

import logging

import asyncpg

from hiring_assistant.config import settings

logger = logging.getLogger(__name__)

_CREATE_CANDIDATE_SCREENINGS = """
CREATE TABLE IF NOT EXISTS candidate_screenings (
    screening_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id       UUID NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    job_id             UUID NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    score              NUMERIC(6, 2) NOT NULL,
    skill_match        NUMERIC(4, 3) NOT NULL,
    experience_match   NUMERIC(4, 3) NOT NULL,
    project_match      NUMERIC(4, 3) NOT NULL,
    semantic_match     NUMERIC(4, 3) NOT NULL DEFAULT 0,
    decision           VARCHAR(20) NOT NULL
                         CHECK (decision IN ('SHORTLIST', 'MAYBE', 'REJECT')),
    strengths          JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_skills     JSONB NOT NULL DEFAULT '[]'::jsonb,
    risk_flags         JSONB NOT NULL DEFAULT '[]'::jsonb,
    reasoning          TEXT NOT NULL DEFAULT '',
    retrieved_snippets JSONB NULL,
    created_at         TIMESTAMPTZ DEFAULT NOW(),
    updated_at         TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (candidate_id, job_id)
)
"""

_IDX_JOB_SCORE = """
CREATE INDEX IF NOT EXISTS idx_candidate_screenings_job_score
    ON candidate_screenings(job_id, score DESC)
"""

_IDX_CANDIDATE = """
CREATE INDEX IF NOT EXISTS idx_candidate_screenings_candidate_id
    ON candidate_screenings(candidate_id)
"""

_TRIGGER_UPDATED_AT = """
CREATE OR REPLACE TRIGGER trigger_candidate_screenings_updated_at
    BEFORE UPDATE ON candidate_screenings
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column()
"""


async def ensure_resume_screening_schema(conn: asyncpg.Connection) -> None:
    """Match db/migrations/002_resume_screening.sql; safe to run every process start."""
    try:
        await conn.execute(
            "ALTER TABLE candidates ADD COLUMN IF NOT EXISTS resume_text TEXT"
        )
        await conn.execute(_CREATE_CANDIDATE_SCREENINGS)
        await conn.execute(_IDX_JOB_SCORE)
        await conn.execute(_IDX_CANDIDATE)
    except asyncpg.PostgresError as e:
        if getattr(e, "sqlstate", None) == "42501":
            logger.warning(
                "Could not auto-apply schema 002 (insufficient_privilege). "
                "Run scripts/apply_screening_migration.sh as a DB owner."
            )
            return
        raise
    try:
        await conn.execute(_TRIGGER_UPDATED_AT)
    except asyncpg.exceptions.UndefinedFunctionError:
        logger.warning(
            "Skipping candidate_screenings updated_at trigger: "
            "update_updated_at_column() missing (run 001_initial_schema.sql)."
        )


async def ensure_pgvector_resume_schema(conn: asyncpg.Connection) -> None:
    """Match db/migrations/003_pgvector_resume_chunks.sql; no-op if vector is unavailable."""
    try:
        await conn.execute('CREATE EXTENSION IF NOT EXISTS vector')
    except asyncpg.PostgresError as e:
        logger.warning(
            "Skipping pgvector / resume_chunks (extension unavailable or no privilege): %s",
            e,
        )
        return

    dim = int(settings.embedding_dimensions)
    create_chunks = f"""
CREATE TABLE IF NOT EXISTS resume_chunks (
    chunk_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id  UUID NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    chunk_index   INT NOT NULL,
    content       TEXT NOT NULL,
    embedding     vector({dim}) NOT NULL,
    created_at    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (candidate_id, chunk_index)
)
"""
    try:
        await conn.execute(create_chunks)
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_resume_chunks_candidate_id "
            "ON resume_chunks(candidate_id)"
        )
    except asyncpg.PostgresError as e:
        if getattr(e, "sqlstate", None) == "42501":
            logger.warning("Could not create resume_chunks (insufficient_privilege): %s", e)
            return
        raise

    try:
        await conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_resume_chunks_embedding_hnsw
            ON resume_chunks USING hnsw (embedding vector_cosine_ops)
            """
        )
    except asyncpg.PostgresError as e:
        logger.warning(
            "Could not create HNSW index on resume_chunks (optional): %s",
            e,
        )
