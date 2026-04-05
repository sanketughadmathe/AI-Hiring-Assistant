-- =============================================================================
-- Resume text + screening results (works on any Postgres; no pgvector required)
-- Run 003_pgvector_resume_chunks.sql when using a pgvector-enabled server/image.
-- =============================================================================

ALTER TABLE candidates ADD COLUMN IF NOT EXISTS resume_text TEXT;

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
);

CREATE INDEX IF NOT EXISTS idx_candidate_screenings_job_score
    ON candidate_screenings(job_id, score DESC);
CREATE INDEX IF NOT EXISTS idx_candidate_screenings_candidate_id
    ON candidate_screenings(candidate_id);

CREATE OR REPLACE TRIGGER trigger_candidate_screenings_updated_at
    BEFORE UPDATE ON candidate_screenings
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
