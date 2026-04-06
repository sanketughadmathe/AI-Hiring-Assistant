#!/usr/bin/env bash
# Apply pgvector + screening schema (002). Requires psql and DATABASE_URL.
# Example:  export DATABASE_URL='postgresql://postgres:postgres@127.0.0.1:5432/hiring_assistant'
#           ./scripts/apply_screening_migration.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SQL_CORE="$ROOT/src/hiring_assistant/db/migrations/002_resume_screening.sql"
SQL_VEC="$ROOT/src/hiring_assistant/db/migrations/003_pgvector_resume_chunks.sql"
if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "Set DATABASE_URL to your Postgres connection string." >&2
  exit 1
fi
if [[ ! -f "$SQL_CORE" ]]; then
  echo "Missing $SQL_CORE" >&2
  exit 1
fi
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$SQL_CORE"
echo "Applied 002_resume_screening.sql"
if [[ "${SKIP_PGVECTOR:-}" == "1" ]]; then
  echo "SKIP_PGVECTOR=1 set; skipping 003 (no vector search until pgvector is available)."
  exit 0
fi
if [[ ! -f "$SQL_VEC" ]]; then
  echo "Missing $SQL_VEC" >&2
  exit 1
fi
if psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$SQL_VEC"; then
  echo "Applied 003_pgvector_resume_chunks.sql"
else
  echo "Note: 003 failed (pgvector not installed on this Postgres). Resume PATCH/screening still work; vector search needs pgvector image + re-run 003." >&2
  exit 0
fi
