-- Wall-clock duration of the last full screening run (ms), for observability / UI.
ALTER TABLE candidate_screenings
    ADD COLUMN IF NOT EXISTS screening_duration_ms INTEGER NULL;

COMMENT ON COLUMN candidate_screenings.screening_duration_ms IS
    'Milliseconds for last completed run_screening (reindex, retrieval, Gemini, upsert, pipeline).';
