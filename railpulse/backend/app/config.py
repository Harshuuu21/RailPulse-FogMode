"""Settings, read once from environment variables (or a .env file in development)."""
from __future__ import annotations

import os
from pathlib import Path

try:  # python-dotenv is optional in production (Vercel injects env vars)
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")
    load_dotenv(root / "backend" / ".env")
except ImportError:  # pragma: no cover
    pass

DEV_SECRET = "dev-only-secret-change-me"


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip() or "sqlite:///./railpulse.db"
    # Neon/Heroku style URLs -> SQLAlchemy + psycopg 3 driver
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings:
    database_url: str = _db_url()
    jwt_secret: str = os.getenv("JWT_SECRET", DEV_SECRET)
    jwt_hours: int = int(os.getenv("JWT_HOURS", "12"))
    environment: str = os.getenv("ENVIRONMENT", "development")
    cors_origins: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
        if o.strip()
    ]
    # Actual times may be entered up to this many minutes ahead of the server clock (phone clock drift).
    clock_tolerance_min: int = 2
    # Demo only: after this many minutes without any recorded activity, the next visit starts fresh
    # demo journeys (old ones are archived, never deleted). 0 turns it off.
    demo_auto_reset_min: int = int(os.getenv("DEMO_AUTO_RESET_MINUTES", "60"))
    # Fog Mode notifications outside the app. "log" (default) records what would be sent without
    # sending anything; "sns" sends SMS and email through Amazon SNS.
    notify_driver: str = os.getenv("NOTIFY_DRIVER", "log").strip().lower()
    aws_region: str = os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))
    sns_topic_arn: str = os.getenv("SNS_TOPIC_ARN", "").strip()       # email alerts (subscriptions filter by journey)
    sms_daily_limit: int = int(os.getenv("SMS_DAILY_LIMIT", "20"))     # per journey, protects against runaway cost


settings = Settings()

if settings.environment == "production" and settings.jwt_secret == DEV_SECRET:
    raise RuntimeError("JWT_SECRET must be set in production.")
