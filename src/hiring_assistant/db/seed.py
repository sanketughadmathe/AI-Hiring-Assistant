"""
Seed script — populates AlloyDB with sample data for development and testing.

Usage:
    python -m hiring_assistant.db.seed

This script:
    1. Connects to AlloyDB via standard DATABASE_URL
    2. Inserts sample jobs
    3. Inserts sample candidates linked to those jobs
    4. Prints a summary of seeded data
"""

import asyncio
import logging

from hiring_assistant.db.connection import close_db_pool, get_db_pool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SAMPLE_JOBS = [
    {
        "title": "Senior Python Engineer",
        "description": (
            "We are looking for a Senior Python Engineer with strong experience "
            "in FastAPI, async programming, and cloud-native development on GCP. "
            "You will design and build scalable microservices, mentor junior "
            "engineers, and contribute to our AI platform architecture."
        ),
        "requirements": [
            "5+ years Python experience",
            "FastAPI / Django expertise",
            "AWS or GCP cloud experience",
            "Strong SQL and database design skills",
            "Experience with async programming (asyncio, asyncpg)",
        ],
        "status": "open",
    },
    {
        "title": "Frontend Engineer (React)",
        "description": (
            "Join our product team to build beautiful, performant user interfaces. "
            "You will work closely with designers and backend engineers to ship "
            "features that delight our users."
        ),
        "requirements": [
            "3+ years React.js experience",
            "TypeScript proficiency",
            "CSS/Tailwind expertise",
            "Experience with state management (Redux, Zustand)",
            "Unit testing with Jest/Vitest",
        ],
        "status": "open",
    },
    {
        "title": "DevOps Engineer",
        "description": (
            "We need a DevOps Engineer to build and maintain our CI/CD pipelines, "
            "manage Kubernetes clusters, and ensure 99.9% uptime for our "
            "production services."
        ),
        "requirements": [
            "3+ years DevOps/SRE experience",
            "Kubernetes and Docker expertise",
            "Terraform or Pulumi IaC",
            "GCP or AWS certification preferred",
            "Strong scripting skills (Bash, Python)",
        ],
        "status": "open",
    },
]


SAMPLE_CANDIDATES = [
    {
        "name": "Priya Sharma",
        "email": "priya.sharma@example.com",
        "phone": "+91-9876543210",
        "job_index": 0,  # Senior Python Engineer
        "status": "Applied",
    },
    {
        "name": "Rahul Mehta",
        "email": "rahul.mehta@example.com",
        "phone": "+91-9876543211",
        "job_index": 0,  # Senior Python Engineer
        "status": "Screening",
    },
    {
        "name": "Ananya Patel",
        "email": "ananya.patel@example.com",
        "phone": "+91-9876543212",
        "job_index": 1,  # Frontend Engineer
        "status": "Interview",
    },
    {
        "name": "Vikram Singh",
        "email": "vikram.singh@example.com",
        "phone": "+91-9876543213",
        "job_index": 2,  # DevOps Engineer
        "status": "Applied",
    },
]


async def seed():
    """Seed AlloyDB with sample jobs and candidates."""
    pool = await get_db_pool()

    async with pool.acquire() as conn:
        # --- Clear existing data (order matters due to FK constraints) ---
        logger.info("🗑️  Clearing existing seed data...")
        await conn.execute("DELETE FROM interview_logs")
        await conn.execute("DELETE FROM communications")
        await conn.execute("DELETE FROM candidates")
        await conn.execute("DELETE FROM jobs")

        # --- Insert jobs ---
        logger.info("📝 Seeding jobs...")
        job_ids = []
        for job in SAMPLE_JOBS:
            row = await conn.fetchrow(
                """
                INSERT INTO jobs (title, description, requirements, status)
                VALUES ($1, $2, $3, $4)
                RETURNING job_id
                """,
                job["title"],
                job["description"],
                job["requirements"],
                job["status"],
            )
            job_ids.append(row["job_id"])
            logger.info(f"   ✅ {job['title']} (ID: {row['job_id']})")

        # --- Insert candidates ---
        logger.info("👤 Seeding candidates...")
        for candidate in SAMPLE_CANDIDATES:
            job_id = job_ids[candidate["job_index"]]
            row = await conn.fetchrow(
                """
                INSERT INTO candidates (name, email, phone, job_id, status)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING candidate_id
                """,
                candidate["name"],
                candidate["email"],
                candidate["phone"],
                job_id,
                candidate["status"],
            )
            logger.info(
                f"   ✅ {candidate['name']} → {SAMPLE_JOBS[candidate['job_index']]['title']} "
                f"({candidate['status']})"
            )

        # --- Summary ---
        job_count = await conn.fetchval("SELECT COUNT(*) FROM jobs")
        candidate_count = await conn.fetchval("SELECT COUNT(*) FROM candidates")
        logger.info(f"\n🎉 Seed complete: {job_count} jobs, {candidate_count} candidates")


async def main():
    try:
        await seed()
    finally:
        await close_db_pool()


if __name__ == "__main__":
    asyncio.run(main())
