"""Common source-connector interface + isolated, health-tracked sync runs (CLAUDE.md rule 6).

Every source module (drive, gmail, granola, keep, nexus, calendar) implements SourceAdapter:

    list_changed(db, since) -> list[DocumentRef]      # new, changed and deleted docs since last sync
    fetch_passages(db, ref) -> list[ParsedPassage]    # text split into passages with exact locations

and is synced through `run_source_sync(db, "drive", fn)`, which:
- skips the source when its feature flag is off,
- records last_sync_at / last_success_at / consecutive_failures / last_error(+at) on `sources`,
- never lets one source's exception escape (other sources keep running),
- stores only content-free error text (exception type + short reason).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import SOURCE_TYPES, Source, utcnow
from api.parsing import ParsedPassage

log = logging.getLogger("cos.sources")


@dataclass
class DocumentRef:
    source_type: str
    source_id: str  # stable id in the source (Drive file id, Gmail message id, laptop path hash, ...)
    title: str
    modified_at: datetime | None = None
    deleted: bool = False
    link: str | None = None
    path: str | None = None  # human path, e.g. "Google Drive › Placements › CV.pdf"
    mime: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)  # email from/to/date/thread_id, size, ...


class SourceAdapter(Protocol):
    source_type: str

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]: ...

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]: ...


class SourceDisabled(RuntimeError):
    pass


class ItemGone(Exception):
    """An item vanished at the source between listing and fetching (e.g. a deleted email): skip it."""


def flag_enabled(source_type: str) -> bool:
    return bool(getattr(get_settings(), f"source_{source_type}_enabled", False))


def get_source_row(db: Session, source_type: str) -> Source:
    row = db.scalars(select(Source).where(Source.type == source_type)).first()
    if row is None:
        row = Source(type=source_type, enabled=flag_enabled(source_type), consecutive_failures=0)
        db.add(row)
        db.flush()
    return row


def ensure_source_rows(db: Session) -> None:
    for t in SOURCE_TYPES:
        row = get_source_row(db, t)
        row.enabled = flag_enabled(t)


def record_success(db: Session, source_type: str, stats: dict[str, Any] | None = None) -> None:
    row = get_source_row(db, source_type)
    now = utcnow()
    row.last_sync_at = now
    row.last_success_at = now
    row.consecutive_failures = 0
    row.last_error = None
    if stats is not None:
        row.stats = stats


def describe_failure(exc: BaseException) -> str:
    """Short, content-free description: exception type plus, for Google API errors, the HTTP status and
    Google's own short reason phrase (e.g. "HttpError 403: Rate Limit Exceeded"). Never request or response bodies."""
    name = type(exc).__name__
    status = getattr(getattr(exc, "resp", None), "status", None)
    if status is None:
        return f"{name}: sync failed"
    reason = " ".join(str(getattr(exc, "reason", "") or "").split())[:80]
    return f"{name} {status}: {reason}" if reason else f"{name} {status}"


def record_failure(db: Session, source_type: str, exc: BaseException) -> int:
    """Returns the new consecutive failure count. Message is content-free by construction."""
    row = get_source_row(db, source_type)
    now = utcnow()
    row.last_sync_at = now
    row.last_error = describe_failure(exc)
    row.last_error_at = now
    row.consecutive_failures = (row.consecutive_failures or 0) + 1
    return row.consecutive_failures


def add_unreadable(db: Session, source_type: str, name: str, reason: str) -> None:
    """List a file Settings shows under "Couldn't read" (file NAME only, never content)."""
    row = get_source_row(db, source_type)
    current = list(row.unreadable or [])
    current = [u for u in current if u.get("name") != name][-49:]
    current.append({"name": name, "reason": reason[:80], "at": utcnow().isoformat()})
    row.unreadable = current


def run_source_sync(db: Session, source_type: str, fn: Callable[[Session], dict[str, Any] | None]) -> bool:
    """Run one source's sync in a SAVEPOINT so a failure rolls back only that source's partial writes."""
    if not flag_enabled(source_type):
        return False
    try:
        with db.begin_nested():
            stats = fn(db)
        record_success(db, source_type, stats)
        return True
    except Exception as exc:
        failures = record_failure(db, source_type, exc)
        log.warning("source sync failed source=%s error=%s failures=%d", source_type, describe_failure(exc),
                    failures)
        return False
