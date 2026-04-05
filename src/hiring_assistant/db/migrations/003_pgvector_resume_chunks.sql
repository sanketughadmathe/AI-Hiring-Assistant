-- =============================================================================
-- pgvector extension + resume_chunks (requires Postgres with pgvector installed)
-- Use image: pgvector/pgvector:pg17 (see docker-compose.yml)
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS resume_chunks (
    chunk_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id  UUID NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    chunk_index   INT NOT NULL,
    content       TEXT NOT NULL,
    embedding     vector(768) NOT NULL,
    created_at    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (candidate_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_resume_chunks_candidate_id ON resume_chunks(candidate_id);

CREATE INDEX IF NOT EXISTS idx_resume_chunks_embedding_hnsw
    ON resume_chunks USING hnsw (embedding vector_cosine_ops);
