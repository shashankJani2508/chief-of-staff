"""Shared pytest fixtures. Tests never call live services:
- database: a throwaway `cos_test` database on the embedded Postgres, migrated with Alembic
- LLM: FakeLLM (queue responses with fake_llm.push(...)); embeddings: LocalHashEmbedder
- no Gemini keys, scheduler off, fixtures off

Fixtures: `db` (Session, tables truncated before each test), `client` (anonymous TestClient),
`auth_client` (signed in as the allowed email), `fake_llm`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

from cryptography.fernet import Fernet

TEST_EMAIL = "shashank@example.test"
TEST_KEY = Fernet.generate_key().decode()

os.environ.update(
    {
        "APP_ENV": "test",
        "ALLOWED_EMAIL": TEST_EMAIL,
        "DATA_ENCRYPTION_KEY": TEST_KEY,
        "SESSION_SECRET": "test-session-secret",
        "LLM_PROVIDER": "fake",
        "GEMINI_API_KEYS": "",
        "GEMINI_DATA_POLICY": "fixtures_only",
        "EMBEDDINGS_PROVIDER": "local",
        "SCHEDULER_ENABLED": "false",
        "FIXTURES": "false",
        "DEV_LOGIN": "false",
        "SOURCE_GMAIL_ENABLED": "false",
        "SOURCE_DRIVE_ENABLED": "false",
        "SOURCE_CALENDAR_ENABLED": "false",
        "SOURCE_NEXUS_ENABLED": "false",
        "NEXUS_MCP_URL": "",
        "REMINDER_EARLY_MIN": "0",
        "GOOGLE_CLIENT_ID": "test-client-id",
        "GOOGLE_CLIENT_SECRET": "test-client-secret",
        "VAPID_PUBLIC_KEY": "",
        "VAPID_PRIVATE_KEY": "",
        "APP_BASE_URL": "http://testserver",
    }
)

import logging  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from api.config import REPO_ROOT, get_settings  # noqa: E402

# One database per test process, so parallel test runs never collide.
TEST_DB = os.environ.get("COS_TEST_DB") or f"cos_test_{os.getpid()}"
logging.getLogger("pgserver").setLevel(logging.CRITICAL)  # silence its atexit chatter


def _test_url() -> str:
    # A fresh data folder per test run (OS temp dir), separate from the dev database. A server force-killed
    # by a restart cannot recover on Windows, so a reused folder would block every later run.
    import tempfile

    import pgserver

    data_dir = os.environ.get("COS_TEST_PGDATA") or tempfile.mkdtemp(prefix="cos-pgtest-")
    srv = pgserver.get_server(data_dir, cleanup_mode="stop")
    base = srv.get_uri().rsplit("/", 1)[0]
    with psycopg.connect(base + "/postgres", autocommit=True) as conn:
        conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s", (TEST_DB,)
        )
        conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}"')
        conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    return "postgresql+psycopg://" + base.split("://", 1)[1] + "/" + TEST_DB


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[str]:
    url = _test_url()
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    from api.crypto import reset_key_cache
    from api.db import reset_engine_cache

    reset_key_cache()
    reset_engine_cache()
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "api" / "migrations"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")
    import api.features  # noqa: F401  (register handlers/jobs like the real app)

    yield url
    from api.db import get_engine

    get_engine().dispose()
    try:
        base = url.rsplit("/", 1)[0].replace("postgresql+psycopg://", "postgresql://")
        with psycopg.connect(base + "/postgres", autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
    except Exception:  # noqa: S110 (a leftover test database is harmless)
        pass


def _truncate_all(db: Session) -> None:
    tables = [
        r[0]
        for r in db.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")
        )
    ]
    if tables:
        db.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
        db.commit()


@pytest.fixture
def db(_database: str) -> Iterator[Session]:
    from api.db import _session_factory

    session = _session_factory()()
    _truncate_all(session)
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def fake_llm() -> Iterator[object]:
    from api.llm import FakeLLM, set_llm

    llm = FakeLLM()
    set_llm(llm)
    yield llm
    set_llm(None)


@pytest.fixture(autouse=True)
def _local_embedder() -> Iterator[None]:
    from api.embeddings import LocalHashEmbedder, set_embedder

    set_embedder(LocalHashEmbedder(get_settings().embedding_dim))
    yield
    set_embedder(None)


@pytest.fixture
def client(db: Session) -> Iterator[object]:
    from fastapi.testclient import TestClient

    from api.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def auth_client(client: object, db: Session) -> object:
    """TestClient carrying a valid session cookie for TEST_EMAIL."""
    from fastapi import Response

    from api.deps import COOKIE, set_session_cookie

    resp = Response()
    set_session_cookie(resp, db, TEST_EMAIL)
    db.commit()
    raw = resp.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
    client.cookies.set(COOKIE, raw)  # type: ignore[attr-defined]
    return client
