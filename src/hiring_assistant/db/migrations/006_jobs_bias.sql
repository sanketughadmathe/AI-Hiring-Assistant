-- JD bias analysis (Gemini) persisted on job create for analytics and UI warnings.
ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS bias_score SMALLINT NOT NULL DEFAULT 0
        CHECK (bias_score >= 0 AND bias_score <= 100),
    ADD COLUMN IF NOT EXISTS bias_detected BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS bias_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS bias_summary TEXT,
    ADD COLUMN IF NOT EXISTS bias_checked_at TIMESTAMPTZ;
