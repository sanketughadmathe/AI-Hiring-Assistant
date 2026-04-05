"""
FastAPI application shell and configuration.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from google.adk.apps.app import App
from google.adk.runners import InMemoryRunner

from dotenv import load_dotenv
load_dotenv()


# Tools
from hiring_assistant.db.connection import get_db_pool, close_db_pool
from hiring_assistant.agents.primary_agent import primary_agent

import logging

logger = logging.getLogger(__name__)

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
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Import routes after app definition
from hiring_assistant.api import routes
app.include_router(routes.router)

import os
from fastapi.staticfiles import StaticFiles

# Mount frontend
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
frontend_dir = os.path.join(ROOT_DIR, "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
else:
    logger.warning(f"Frontend directory not found at {frontend_dir}. UI will not be served.")
