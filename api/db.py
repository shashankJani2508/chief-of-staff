"""Database engine and sessions.

DATABASE_URL=embedded starts a local Postgres 16 + pgvector from the `pgserver` package (development
only, no Docker needed). Otherwise DATABASE_URL is a normal postgres URL (e.g. Neon), and
`postgres://` / `postgresql://` are rewritten to the psycopg 3 driver; the query string (for Neon:
`sslmode=require&channel_binding=require`) is passed through to libpq unchanged.
Only transaction-scoped advisory locks are used, so Neon's PgBouncer pooler (transaction mode) is safe.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from api.config import get_settings

EMBEDDED_DB_NAME = "chief_of_staff"


def _normalise(url: str) -> str:
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def embedded_url(data_dir: str, db_name: str = EMBEDDED_DB_NAME) -> str:
    """Start (or reuse) the embedded Postgres server and make sure `db_name` exists."""
    import pgserver  # dev-only dependency

    srv = pgserver.get_server(data_dir, cleanup_mode=None)  # keep running between processes
    exists = srv.psql(f"SELECT 1 FROM pg_database WHERE datname = '{db_name}';")  # noqa: S608 (constant name)
    if "1 row" not in exists:
        srv.psql(f'CREATE DATABASE "{db_name}";')
    base = srv.get_uri()  # postgresql://postgres:@127.0.0.1:<port>/postgres
    return _normalise(base.rsplit("/", 1)[0] + "/" + db_name)


def resolve_database_url() -> str:
    s = get_settings()
    if s.database_url == "embedded":
        if s.is_prod:
            raise RuntimeError("DATABASE_URL=embedded is not allowed in production")
        return embedded_url(s.embedded_pg_dir)
    return _normalise(s.database_url)


CONNECT_TIMEOUT_S = 10  # libpq connect_timeout: an unreachable database fails fast instead of hanging


@lru_cache
def get_engine() -> Engine:
    args = {"connect_timeout": CONNECT_TIMEOUT_S}
    if get_settings().db_null_pool:
        # Serverless: no connections kept between requests (a frozen or recycled function instance would
        # otherwise hold dead sockets). Neon's pooled (-pooler) host does the pooling instead.
        return create_engine(resolve_database_url(), poolclass=NullPool, connect_args=args, future=True)
    return create_engine(resolve_database_url(), pool_pre_ping=True, connect_args=args, future=True)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = _session_factory()()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """For jobs and scripts: commit on success, roll back on error."""
    db = _session_factory()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def try_advisory_xact_lock(db: Session, key: int) -> bool:
    """Transaction-scoped PostgreSQL advisory lock for singleton jobs (released on commit/rollback)."""
    return bool(db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": key}).scalar())


def reset_engine_cache() -> None:
    """For tests that point the app at a different database."""
    _session_factory.cache_clear()
    get_engine.cache_clear()
