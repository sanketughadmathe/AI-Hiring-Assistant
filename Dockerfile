# =============================================================================
# AI Hiring Assistant — Production Dockerfile
# Multi-stage build: install deps in builder, copy to slim runtime image.
# =============================================================================

# ---------- Stage 1: Builder ----------
FROM python:3.13-slim AS builder

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency files first (layer caching)
COPY pyproject.toml uv.lock ./

# Install production dependencies only (no dev group)
RUN uv sync --frozen --no-dev --no-install-project

# Copy application source
COPY src/ src/

# ---------- Stage 2: Runtime ----------
FROM python:3.13-slim AS runtime

WORKDIR /app

# Copy virtualenv and source from builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src

# Install Node.js so that ADK can run MCP servers via npx (Stdio)
RUN apt-get update && apt-get install -y nodejs npm && rm -rf /var/lib/apt/lists/*

# Put the venv's Python on PATH
ENV PATH="/app/.venv/bin:$PATH"
# Ensure Python can find the hiring_assistant package
ENV PYTHONPATH="/app/src"
# Prevent Python from buffering stdout/stderr (better Cloud Run logging)
ENV PYTHONUNBUFFERED=1

# Cloud Run injects PORT (default 8080)
ENV PORT=8080
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

# Run uvicorn — Cloud Run sets PORT via env var
CMD ["uvicorn", "hiring_assistant.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
