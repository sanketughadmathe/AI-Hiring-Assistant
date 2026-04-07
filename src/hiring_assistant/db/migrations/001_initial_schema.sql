-- =============================================================================
-- AI Hiring Assistant — Initial Schema Migration
-- Database: AlloyDB (PostgreSQL-compatible)
-- =============================================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ---------------------------------------------------------
-- Table: jobs
-- Stores job descriptions and their metadata
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS jobs (
    job_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title         VARCHAR(255) NOT NULL,
    description   TEXT,
    requirements  TEXT[],
    status        VARCHAR(50) DEFAULT 'open'
                  CHECK (status IN ('open', 'closed', 'draft', 'paused')),
    bias_score    SMALLINT NOT NULL DEFAULT 0
                  CHECK (bias_score >= 0 AND bias_score <= 100),
    bias_detected BOOLEAN NOT NULL DEFAULT FALSE,
    bias_flags    JSONB NOT NULL DEFAULT '[]'::jsonb,
    bias_summary  TEXT,
    bias_checked_at TIMESTAMPTZ,
    created_at    TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ---------------------------------------------------------
-- Table: candidates
-- Stores candidate profiles linked to a job
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS candidates (
    candidate_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                  VARCHAR(255) NOT NULL,
    email                 VARCHAR(255) NOT NULL,
    phone                 VARCHAR(20),
    job_id                UUID REFERENCES jobs(job_id) ON DELETE SET NULL,
    status                VARCHAR(50) DEFAULT 'Applied'
                          CHECK (status IN (
                              'Applied', 'Screening', 'Interview',
                              'Offer', 'Hired', 'Rejected'
                          )),
    interview_scheduled   BOOLEAN DEFAULT FALSE,
    interview_datetime    TIMESTAMP WITH TIME ZONE,
    notes                 TEXT,
    created_at            TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at            TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ---------------------------------------------------------
-- Table: communications
-- Logs all emails sent to candidates
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS communications (
    comm_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id  UUID REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    type          VARCHAR(100) NOT NULL
                  CHECK (type IN (
                      'acknowledgement', 'interview_invite',
                      'rejection', 'offer', 'follow_up', 'other'
                  )),
    subject       VARCHAR(255),
    body          TEXT,
    sent_at       TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ---------------------------------------------------------
-- Table: interview_logs
-- Tracks scheduled interviews and their calendar events
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS interview_logs (
    log_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id      UUID REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    calendar_event_id VARCHAR(255),
    scheduled_at      TIMESTAMP WITH TIME ZONE,
    interviewer       VARCHAR(255),
    status            VARCHAR(50) DEFAULT 'scheduled'
                      CHECK (status IN ('scheduled', 'completed', 'cancelled', 'rescheduled')),
    created_at        TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ---------------------------------------------------------
-- Indexes for common query patterns
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_candidates_job_id ON candidates(job_id);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status);
CREATE INDEX IF NOT EXISTS idx_candidates_email ON candidates(email);
CREATE INDEX IF NOT EXISTS idx_communications_candidate_id ON communications(candidate_id);
CREATE INDEX IF NOT EXISTS idx_interview_logs_candidate_id ON interview_logs(candidate_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

-- ---------------------------------------------------------
-- Trigger: auto-update updated_at on row modification
-- ---------------------------------------------------------
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trigger_jobs_updated_at
    BEFORE UPDATE ON jobs
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE OR REPLACE TRIGGER trigger_candidates_updated_at
    BEFORE UPDATE ON candidates
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

