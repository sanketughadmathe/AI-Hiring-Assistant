#!/usr/bin/env python3
"""Quick database diagnostic script."""

import asyncio
import os

import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def diagnose():
    db_url = os.getenv("DATABASE_URL")
    print(f"🔍 Connecting to: {db_url}\n")

    try:
        conn = await asyncpg.connect(db_url)
        print("✅ Connection successful\n")

        # Check database name
        db_name = await conn.fetchval("SELECT current_database()")
        print(f"📊 Current database: {db_name}\n")

        # List all tables
        tables = await conn.fetch("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
        """)

        print(f"📋 Tables found ({len(tables)}):")
        table_names = [t["table_name"] for t in tables]
        for name in table_names:
            print(f"   ✓ {name}")

        print()

        # Check for specific required tables
        required = ["jobs", "candidates", "communications", "candidate_screenings"]
        for table in required:
            if table in table_names:
                count = await conn.fetchval(f"SELECT COUNT(*) FROM {table}")
                print(f"✅ {table}: exists ({count} rows)")
            else:
                print(f"❌ {table}: MISSING")

        print()

        # Check if migration 001 was run
        if "candidates" not in table_names:
            print("⚠️  MIGRATION 001 NOT APPLIED!")
            print(
                '   Run: psql "host=34.21.102.86 port=5432 user=postgres password=32981765 dbname=hiring_assistant sslmode=require" \\'
            )
            print(
                "        -f src/hiring_assistant/db/migrations/001_initial_schema.sql"
            )

        await conn.close()

    except asyncpg.InvalidPasswordError:
        print("❌ Authentication failed - wrong password")
    except asyncpg.InvalidCatalogNameError:
        print("❌ Database 'hiring_assistant' does not exist")
        print("   Run: CREATE DATABASE hiring_assistant;")
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")


asyncio.run(diagnose())
