"""
AI Hiring Assistant — FastAPI application entry point.

Manages application lifecycle (DB pool init/teardown) and
mounts all API routes.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from hiring_assistant.api.routes import router
from hiring_assistant.config import settings
from hiring_assistant.db.connection import close_db_pool, get_db_pool

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan handler — runs on startup and shutdown.

    Startup:  Initialise AlloyDB connection pool.
    Shutdown: Gracefully close the pool and connector.
    """
    logger.info("🚀 Starting AI Hiring Assistant...")
    logger.info(f"   Environment: {settings.app_env}")
    logger.info(f"   GCP Project: {settings.gcp_project_id}")

    # Initialise DB pool
    try:
        pool = await get_db_pool()
        logger.info("✅ AlloyDB connection pool initialised")
        # Quick health check
        async with pool.acquire() as conn:
            result = await conn.fetchval("SELECT 1")
            logger.info(f"✅ AlloyDB health check passed (result={result})")
    except Exception as e:
        logger.error(f"❌ Failed to connect to AlloyDB: {e}")
        logger.warning("⚠️  App starting without DB — some features will be unavailable")

    yield  # App is running

    # Shutdown
    logger.info("🛑 Shutting down AI Hiring Assistant...")
    await close_db_pool()
    logger.info("✅ AlloyDB connection pool closed")


app = FastAPI(
    title="AI Hiring Assistant",
    description=(
        "Multi-agent AI recruitment system built on Google ADK + Gemini 2.5 Flash. "
        "Automates JD drafting, candidate tracking, interview scheduling, "
        "and email communication."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Mount routes
app.include_router(router)
