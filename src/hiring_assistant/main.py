"""
FastAPI application shell and configuration.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from google.adk.apps.app import App
from google.adk.runners import InMemoryRunner

load_dotenv()


# Tools
import logging

from hiring_assistant.agents.primary_agent import primary_agent
from hiring_assistant.db.connection import close_db_pool, get_db_pool

logger = logging.getLogger(__name__)

# Repo root (…/AI-Hiring-Assistant) when running from src layout
_FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

# Global instances available to the API routes
app_instance: App | None = None
runner: InMemoryRunner | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifecycle manager for the FastAPI application.
    Initializes the database pool and ADK runner.
    """
    global app_instance, runner

    # 1. Initialize DB pool
    logger.info("Initializing database connection pool...")
    await get_db_pool()

    # 2. Initialize ADK App & Runner
    logger.info("Initializing ADK Runner...")

    app_instance = App(
        name="hiring_assistant",
        root_agent=primary_agent,
    )
    runner = InMemoryRunner(app=app_instance)

    yield

    # Teardown
    logger.info("Closing database connection pool...")
    await close_db_pool()


app = FastAPI(
    title="AI Hiring Assistant API",
    description="Multi-agent recruitment system powered by Google ADK and AlloyDB.",
    version="1.0.0",
    lifespan=lifespan,
)

# Browsers reject allow_origins=["*"] together with allow_credentials=True.
# Use * without credentials so file:// or other static dev servers can call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi import Request

@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    """Prevent aggressive browser caching for API endpoints and static assets to avoid stale UI state."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# Import routes after app definition
from hiring_assistant.api import routes

app.include_router(routes.router)

# Serve the SPA from the same origin as the API (avoids CORS when using http://localhost:8000/)
if _FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(_FRONTEND_DIR), html=True),
        name="frontend",
    )
