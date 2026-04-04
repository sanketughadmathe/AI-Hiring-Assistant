#!/usr/bin/env python3
"""
Remove job rows created by pytest / API tests (orphaned titles and descriptions).

Usage (from repo root, with DATABASE_URL in .env):

    PYTHONPATH=src uv run python scripts/cleanup_test_jobs.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

# Repo root: …/AI-Hiring-Assistant
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")


async def main() -> int:
    from hiring_assistant.config import settings
    from hiring_assistant.db.connection import close_db_pool, get_db_pool

    if not (settings.database_url or "").strip():
        print("DATABASE_URL is not set; nothing to do.", file=sys.stderr)
        return 1

    pool = await get_db_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                DELETE FROM jobs
                WHERE title LIKE 'API Test Role%'
                   OR title LIKE 'GET DELETE%'
                   OR title = 'Candidate Test Role'
                   OR title LIKE 'Test Software Engineer%'
                   OR description = 'Created via POST /jobs test.'
                   OR description = 'Write some tests'
                RETURNING job_id, title
                """
            )
    finally:
        await close_db_pool()

    if not rows:
        print("No matching test jobs found.")
        return 0

    print(f"Deleted {len(rows)} test job(s):")
    for r in rows:
        print(f"  - {r['title']} ({r['job_id']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
