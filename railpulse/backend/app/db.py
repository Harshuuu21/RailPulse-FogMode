"""Database engine, sessions, and the append-only guards.

History tables (run_events, eta_revisions) can only grow: the database itself
rejects UPDATE, DELETE and TRUNCATE on them. Corrections are new rows.
"""
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from .config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None) -> Engine:
    url = url or settings.database_url
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    # Serverless (Vercel): no long-lived pool; Neon's pooler does the pooling.
    return create_engine(url, poolclass=NullPool, pool_pre_ping=True)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; everything in RailPulse is UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


APPEND_ONLY_TABLES = ("run_events", "eta_revisions")

_PG_FUNCTION = """
CREATE OR REPLACE FUNCTION railpulse_append_only() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'RailPulse history is append-only: UPDATE, DELETE and TRUNCATE are not allowed';
END;
$$ LANGUAGE plpgsql
"""


def install_append_only_guards(eng: Engine) -> None:
    with eng.begin() as conn:
        if eng.dialect.name == "postgresql":
            conn.exec_driver_sql(_PG_FUNCTION)
            for t in APPEND_ONLY_TABLES:
                conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {t}_no_change ON {t}")
                conn.exec_driver_sql(
                    f"CREATE TRIGGER {t}_no_change BEFORE UPDATE OR DELETE ON {t} "
                    f"FOR EACH ROW EXECUTE FUNCTION railpulse_append_only()"
                )
                conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {t}_no_truncate ON {t}")
                conn.exec_driver_sql(
                    f"CREATE TRIGGER {t}_no_truncate BEFORE TRUNCATE ON {t} "
                    f"FOR EACH STATEMENT EXECUTE FUNCTION railpulse_append_only()"
                )
        elif eng.dialect.name == "sqlite":
            for t in APPEND_ONLY_TABLES:
                for op in ("UPDATE", "DELETE"):
                    conn.exec_driver_sql(
                        f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
                        f"BEGIN SELECT RAISE(ABORT, 'RailPulse history is append-only'); END"
                    )


def add_missing_columns(eng: Engine) -> list[str]:
    """Tiny forward-only migration: create_all() makes new tables but never changes existing ones,
    so add any column the models have and the database lacks (all new columns are nullable or
    defaulted). Safe to run again. Returns what it added."""
    from sqlalchemy import inspect

    added = []
    insp = inspect(eng)
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(dialect=eng.dialect)
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                sql = f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}'
                if default is not None:
                    lit = f"'{default}'" if isinstance(default, str) else str(default)
                    sql += f" DEFAULT {lit}"
                conn.exec_driver_sql(sql)
                added.append(f"{table.name}.{col.name}")
            for idx in table.indexes:                     # indexes on new columns (no-op if present)
                idx.create(bind=conn, checkfirst=True)
    return added


def create_schema(eng: Engine | None = None) -> None:
    from . import models  # noqa: F401  (registers tables)

    eng = eng or engine
    Base.metadata.create_all(eng)
    add_missing_columns(eng)
    install_append_only_guards(eng)
