-- =============================================================================
-- Migration 002: Add interviewer_email to interview_logs
-- Stores the interviewer's email separately so conflict checks can use it
-- as the primary (unique) identifier rather than relying on the name string.
-- =============================================================================

ALTER TABLE interview_logs
    ADD COLUMN IF NOT EXISTS interviewer_email VARCHAR(255);

CREATE INDEX IF NOT EXISTS idx_interview_logs_interviewer_email
    ON interview_logs(lower(interviewer_email));
