"""
Application configuration using Pydantic BaseSettings.

All settings are loaded from environment variables (or a .env file).
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the AI Hiring Assistant."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Google Cloud ---
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"

    # --- Gemini / Vertex AI ---
    # Optional on Google Cloud (uses Vertex AI + ADC if empty).
    # Required for local development if not using local ADC.
    google_api_key: str = ""

    # --- Database (AlloyDB) ---
    # Format: postgresql://postgres:PASSWORD@HOST:5432/hiring_assistant
    # Local dev:  use AlloyDB Public IP
    # Cloud Run:  use AlloyDB Private IP (with --vpc-egress=all-traffic)
    database_url: str = ""

    # --- MCP Servers ---
    calendar_mcp_url: str = "https://gcal.mcp.claude.com/mcp"
    gmail_mcp_url: str = "https://gmail.mcp.claude.com/mcp"

    # --- Candidate form / validation ---
    # Comma-separated domains (case-insensitive). Empty uses gmail.com + icloud.com.
    candidate_email_allowed_domains: str = "gmail.com,icloud.com"

    # --- Application ---
    app_name: str = "hiring_assistant"
    app_env: str = "development"
    log_level: str = "INFO"

    # Fallback company description for candidate emails if none provided in JD
    default_about_us: str = (
        "We are a forward-thinking technology company dedicated to revolutionizing the "
        "recruitment landscape through advanced AI and Large Language Models. We foster "
        "a culture of innovation, technical excellence, and collaboration to build tools "
        "that empower both recruiters and candidates."
    )

    # --- Resume embeddings (Google GenAI) + pgvector dimension ---
    # Use gemini-embedding-001 + output_dimensionality (see resume_embeddings.py).
    # Override with EMBEDDING_MODEL if needed; must match vector(dim) in 003_pgvector_resume_chunks.sql.
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    screening_chunk_chars: int = 1200
    screening_chunk_overlap: int = 200
    screening_retrieval_top_k: int = 5

    # After screening, map decision → pipeline status + templated email (update_status)
    screening_auto_pipeline_update: bool = True

    # Queue run_screening after candidate create / resume update (HTTP + chat add_candidate)
    screening_on_candidate_apply: bool = True

    # Local PDF resume upload (extract text server-side)
    resume_pdf_max_bytes: int = 5 * 1024 * 1024  # 5 MiB

    # Analytics dashboard: assumed manual review hours per candidate (for hours-saved / pitch cards)
    dashboard_manual_hours_per_candidate: float = 48.0

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def candidate_email_allowed_domains_set(self) -> set[str]:
        parts = [
            p.strip().lower()
            for p in self.candidate_email_allowed_domains.split(",")
            if p.strip()
        ]
        return set(parts) if parts else {"gmail.com", "icloud.com"}


# Singleton — import this everywhere
settings = Settings()
