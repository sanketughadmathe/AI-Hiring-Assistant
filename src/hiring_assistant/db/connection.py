"""
AlloyDB connection pool using asyncpg with a standard DATABASE_URL.

Approach (from Google codelab):
    - Local dev:  Public IP + authorized network (your IP)
    - Cloud Run:  Private IP + VPC egress (--vpc-egress=all-traffic)

Connection string format:
    postgresql://postgres:PASSWORD@HOST:5432/hiring_assistant

Usage:
    from hiring_assistant.db.connection import get_db_pool, close_db_pool

    # At startup
    pool = await get_db_pool()

    # Query
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM jobs")

    # At shutdown
    await close_db_pool()
"""

import asyncpg

from hiring_assistant.config import settings
from hiring_assistant.db.ensure_schema import (
    ensure_pgvector_resume_schema,
    ensure_resume_screening_schema,
)

# Module-level pool — initialised once, reused across the app
_pool: asyncpg.Pool | None = None


async def get_db_pool(min_size: int = 2, max_size: int = 10) -> asyncpg.Pool:
    """
    Returns (and lazily creates) the shared asyncpg connection pool.

    Uses a standard PostgreSQL connection string (DATABASE_URL).
    Works with both AlloyDB Public IP (local dev) and
    Private IP (Cloud Run with VPC egress).
    """
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=settings.database_url,
            min_size=min_size,
            max_size=max_size,
        )
        async with _pool.acquire() as conn:
            await ensure_resume_screening_schema(conn)
            await ensure_pgvector_resume_schema(conn)
    return _pool


async def close_db_pool() -> None:
    """Gracefully close the pool. Call at app shutdown."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
