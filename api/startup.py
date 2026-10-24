"""Startup hooks (ensure source rows, rebuild the in-memory BM25 index, seed dev fixtures, ...).

    from api.startup import startup_hook

    @startup_hook("bm25")
    def rebuild(db: Session) -> None: ...

Hooks run in registration order, each in its own transaction; one failing hook never stops the others.
"""

from __future__ import annotations

import logging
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
