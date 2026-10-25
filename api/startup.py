"""Startup hooks (ensure source rows, rebuild the in-memory BM25 index, seed dev fixtures, ...).

    from api.startup import startup_hook

    @startup_hook("bm25")
    def rebuild(db: Session) -> None: ...

Hooks run in registration order, each in its own transaction; one failing hook never stops the others.

Long-running server: the FastAPI lifespan calls `ensure_started()` at boot. Serverless (Vercel): nothing
runs at import or boot; the first request of each cold start calls `ensure_started()` (thread-safe, once
per process), so a slow or failing database never stops the function from loading.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from api.db import session_scope

log = logging.getLogger("cos.startup")

HOOKS: list[tuple[str, Callable[[Session], None]]] = []


def startup_hook(name: str) -> Callable[[Callable[[Session], None]], Callable[[Session], None]]:
    def deco(fn: Callable[[Session], None]) -> Callable[[Session], None]:
        HOOKS.append((name, fn))
        return fn

    return deco


def on_startup() -> None:
    for name, fn in HOOKS:
        try:
            with session_scope() as db:
                fn(db)
            log.info("startup hook ok name=%s", name)
        except Exception as exc:
            log.exception("startup hook failed name=%s type=%s", name, type(exc).__name__)


_started = False
_start_lock = threading.Lock()


def ensure_started() -> bool:
    """Run every hook once per process. Returns True if this call ran them. Never raises."""
    global _started
    if _started:
        return False
    with _start_lock:
        if _started:
            return False
        import api.features  # noqa: F401  (registers handlers, jobs and hooks before they run)

        try:
            on_startup()
        finally:
            _started = True  # each hook already logs its own failure; never retry on every request
    return True


def reset_started() -> None:
    """For tests."""
    global _started
    _started = False
