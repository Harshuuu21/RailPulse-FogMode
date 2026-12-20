"""Create tables, install the append-only guards and load demo data.

Usage (from the backend folder):
    python -m scripts.init_db            # first-time setup (safe to run again)
    python -m scripts.init_db --reset    # start fresh demo runs (old runs are archived, not deleted)

Uses DATABASE_URL_UNPOOLED (Neon's direct connection) when it is set, otherwise DATABASE_URL,
otherwise a local SQLite file.
"""
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass

if os.getenv("DATABASE_URL_UNPOOLED"):
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]

from app.db import SessionLocal, create_schema, engine  # noqa: E402
from app.seed import create_demo_runs, seed_all  # noqa: E402

if __name__ == "__main__":
    print(f"Database: {engine.dialect.name}")
    create_schema()
    with SessionLocal() as db:
        seed_all(db)
        if "--reset" in sys.argv:
            print("New demo runs:", create_demo_runs(db))
    print("Done. Demo password for all seeded accounts: railpulse123")
