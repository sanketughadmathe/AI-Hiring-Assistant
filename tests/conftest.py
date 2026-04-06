"""
Ensure the shared asyncpg pool is closed after each async test so pytest-asyncio
event loops do not reuse a pool bound to a different loop.
"""

import os

import pytest
import pytest_asyncio


@pytest.fixture(scope="session", autouse=True)
def _align_candidates_email_schema_for_tests():
    """
    Apply migration 005 behavior for integration tests: email is not globally unique.
    Safe no-op if constraint already dropped. Requires DATABASE_URL.
    """
    if not os.environ.get("DATABASE_URL"):
        yield
        return

    import asyncio

    import asyncpg

    from hiring_assistant.config import settings

    async def drop_email_unique() -> None:
        try:
            conn = await asyncpg.connect(dsn=settings.database_url)
        except Exception:
            return
        try:
            await conn.execute(
                "ALTER TABLE candidates DROP CONSTRAINT IF EXISTS candidates_email_key"
            )
        finally:
            await conn.close()

    asyncio.run(drop_email_unique())
    yield


@pytest.fixture(scope="session", autouse=True)
def _ensure_jobs_bias_columns_for_tests():
    """Add jobs.bias_* columns if missing (matches migration 006 for integration tests)."""
    if not os.environ.get("DATABASE_URL"):
        yield
        return

    import asyncio

    import asyncpg

    from hiring_assistant.config import settings

    stmts = [
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS bias_score SMALLINT NOT NULL DEFAULT 0",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS bias_detected BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS bias_flags JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS bias_summary TEXT",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS bias_checked_at TIMESTAMPTZ",
    ]

    async def run_alters() -> None:
        try:
            conn = await asyncpg.connect(dsn=settings.database_url)
        except Exception:
            return
        try:
            for sql in stmts:
                try:
                    await conn.execute(sql)
                except Exception:
                    pass
        finally:
            await conn.close()

    asyncio.run(run_alters())
    yield


@pytest_asyncio.fixture(autouse=True)
async def _close_db_pool_after_async_test():
    yield
    from hiring_assistant.db.connection import close_db_pool

    await close_db_pool()
