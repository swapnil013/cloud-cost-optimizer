from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

DEFAULT_ORG = "org_northwind"
_TENANT_TABLES = (
    "cloud_accounts",
    "resources",
    "billing_lines",
    "findings",
    "ingest_jobs",
    "budgets",
    "alert_events",
    "action_logs",
)


def _sqlite_connect_args(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


engine = create_engine(
    settings.database_url,
    connect_args=_sqlite_connect_args(settings.database_url),
    future=True,
)

if settings.database_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:  # noqa: ARG001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_sqlite_org_id() -> None:
    """Add org_id columns to existing SQLite tables and backfill."""
    with engine.begin() as conn:
        user_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()}
        if user_cols and "preferences_json" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN preferences_json TEXT DEFAULT '{}'"))

        for table in _TENANT_TABLES:
            exists = conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name=:t"),
                {"t": table},
            ).fetchone()
            if not exists:
                continue
            cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
            if "org_id" not in cols:
                conn.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN org_id VARCHAR(64) DEFAULT '{DEFAULT_ORG}'")
                )
                conn.execute(
                    text(f"UPDATE {table} SET org_id = :org WHERE org_id IS NULL OR org_id = ''"),
                    {"org": DEFAULT_ORG},
                )


def init_db() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    from app import models  # noqa: F401
    from app.services.auth import ensure_seed_users

    Base.metadata.create_all(bind=engine)
    if settings.database_url.startswith("sqlite"):
        _migrate_sqlite_org_id()
    db = SessionLocal()
    try:
        ensure_seed_users(db)
    finally:
        db.close()
