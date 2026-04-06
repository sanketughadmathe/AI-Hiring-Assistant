-- Allow the same email on multiple candidate rows (apply to multiple roles).
-- Drops the UNIQUE constraint created by 001_initial_schema on candidates.email.
ALTER TABLE candidates DROP CONSTRAINT IF EXISTS candidates_email_key;
