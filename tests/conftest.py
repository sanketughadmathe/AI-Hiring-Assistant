"""
Ensure the shared asyncpg pool is closed after each async test so pytest-asyncio
event loops do not reuse a pool bound to a different loop.
"""

import pytest_asyncio


@pytest_asyncio.fixture(autouse=True)
async def _close_db_pool_after_async_test():
    yield
    from hiring_assistant.db.connection import close_db_pool

    await close_db_pool()
