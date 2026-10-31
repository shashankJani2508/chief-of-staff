"""Sync orchestration for FIND's cloud sources (Drive, Gmail, Granola, Keep) + their scheduled jobs.

Flow per source (inside api.sources.base.run_source_sync, i.e. one SAVEPOINT per source):
  adapter.list_changed(since=last success) -> for each ref: deleted -> mark_deleted, else
  fetch_passages -> upsert_document(personal=True). A file that can't be parsed (ParseError /
  UnsupportedFile) is listed under "Couldn't read" by NAME only and the run continues. Any other
  error aborts that source's run: its writes and its cursor roll back, consecutive_failures goes up,
  and the next run retries. Other sources are unaffected (each job runs on its own).
After a successful run the BM25 index is rebuilt.

The laptop is not synced here: the helper pushes to POST /api/agent/ingest.
Feature flags: SOURCE_<TYPE>_ENABLED (and GOOGLE_KEEP_ENABLED for the Keep scope). Off -> nothing runs.
"""

from __future__ import annotations

import copy
import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Document
from api.parsing import ParseError, UnsupportedFile
from api.scheduler import job
from api.sources.base import (
    DocumentRef,
    ItemGone,
    SourceAdapter,
    SourceDisabled,
    add_unreadable,
    flag_enabled,
    get_source_row,
    run_source_sync,
)
from api.sources.keep import SourceUnavailable

log = logging.getLogger("cos.find.sync")


def _drive() -> SourceAdapter:
    from api.sources.drive import DriveAdapter

    return DriveAdapter()


def _gmail() -> SourceAdapter:
    from api.sources.gmail import GmailAdapter

    return GmailAdapter()


def _granola() -> SourceAdapter:
    from api.sources.granola import GranolaAdapter

    return GranolaAdapter()


def _keep() -> SourceAdapter:
    from api.sources.keep import KeepAdapter

    return KeepAdapter()


ADAPTERS: dict[str, Callable[[], SourceAdapter]] = {
    "drive": _drive, "gmail": _gmail, "granola": _granola, "keep": _keep,
}


def _enabled(source_type: str) -> bool:
    if source_type == "keep" and not get_settings().google_keep_enabled:
        return False  # the keep.readonly scope is only requested when GOOGLE_KEEP_ENABLED is true
    return flag_enabled(source_type)


def _index_ref(db: Session, adapter: SourceAdapter, ref: DocumentRef, stats: dict[str, int]) -> None:
    from api.find.index import mark_deleted, upsert_document

    if ref.deleted:
        mark_deleted(db, ref.source_type, ref.source_id)
        stats["deleted"] += 1
        return
    try:
        passages = adapter.fetch_passages(db, ref)
    except ItemGone:
        mark_deleted(db, ref.source_type, ref.source_id)
        stats["deleted"] += 1
        return
    except (ParseError, UnsupportedFile) as exc:
        reason = str(exc) if isinstance(exc, UnsupportedFile) and str(exc) else type(exc).__name__
        add_unreadable(db, ref.source_type, ref.title, reason)
        stats["unreadable"] += 1
        return
    upsert_document(db, ref, passages, personal=True)
    stats["indexed"] += 1


def _already_indexed(ref: DocumentRef, existing: dict[str, Any]) -> bool:
    """True when this document is already stored and unchanged, so a resumed run can skip it cheaply.

    Gmail messages never change once delivered (a ref only carries its id), so an existing row is enough.
    Other sources compare the modified time the listing already provides.
    """
    if ref.deleted:
        return False
    row = existing.get(ref.source_id)
    if row is None or row[1] is not None:  # unknown, or removed at the source before
        return False
    if ref.source_type == "gmail":
        return True
    return bool(ref.modified_at and row[0] and row[0] >= ref.modified_at)


def sync_source(db: Session, source_type: str, adapter: SourceAdapter | None = None) -> bool:
    """Run one source now. Returns True on success, False if off, unknown, unavailable or failed."""
    if source_type not in ADAPTERS or not _enabled(source_type):
        return False
    started = time.monotonic()
    row = get_source_row(db, source_type)
    since = row.last_success_at
    the_adapter = adapter or ADAPTERS[source_type]()
    note: list[str] = []

    budget_s = get_settings().sync_time_budget_s
    deadline = started + budget_s
    prior_cursor = copy.deepcopy(row.cursor)
    partial: list[bool] = []

    def run(db: Session) -> dict[str, Any]:
        stats = {"listed": 0, "indexed": 0, "skipped": 0, "deleted": 0, "unreadable": 0, "partial": 0}
        try:
            refs = the_adapter.list_changed(db, since)
        except (SourceUnavailable, SourceDisabled) as exc:
            note.append(str(exc)[:120])  # content-free by construction
            return stats
        stats["listed"] = len(refs)
        existing = {sid: (mod, gone) for sid, mod, gone in db.execute(
            select(Document.source_id, Document.modified_at, Document.deleted_at)
            .where(Document.source_type == source_type))}
        for i, ref in enumerate(refs):
            if _already_indexed(ref, existing):
                stats["skipped"] += 1
                continue
            if time.monotonic() > deadline:  # out of time: keep what is saved, finish on the next run
                stats["partial"] = 1
                stats["remaining"] = len(refs) - i
                partial.append(True)
                break
            _index_ref(db, the_adapter, ref, stats)
        pending = getattr(the_adapter, "unreadable", None)
        for name, reason in pending or []:
            add_unreadable(db, source_type, name, reason)
            stats["unreadable"] += 1
        if pending:
            pending.clear()
        return stats

    ok = run_source_sync(db, source_type, run)
    row = get_source_row(db, source_type)
    if ok:
        row.status_note = note[0] if note else None
        if note:  # nothing was synced: keep the old watermark so the first real run starts from it
            row.last_success_at = since
        if partial:  # unfinished: do not move the progress marker, so the next run re-lists and resumes
            row.last_success_at = since
            row.cursor = prior_cursor
        elif not note:
            _rebuild_bm25(db)
    log.info("source sync source=%s ok=%s unavailable=%s ms=%d", source_type, ok, bool(note),
             int((time.monotonic() - started) * 1000))
    return ok and not note


def _rebuild_bm25(db: Session) -> None:
    try:
        from api.find import bm25

        bm25.rebuild(db)
    except Exception as exc:  # the index rebuilds on next search/startup; never fail the sync for it
        log.warning("bm25 rebuild failed type=%s", type(exc).__name__)


_s = get_settings()


@job("sync_drive", minutes=_s.sync_interval_min)
def sync_drive_job(db: Session) -> None:
    sync_source(db, "drive")


@job("sync_gmail", minutes=_s.sync_interval_min)
def sync_gmail_job(db: Session) -> None:
    sync_source(db, "gmail")


@job("sync_granola", minutes=_s.slow_sync_interval_min)
def sync_granola_job(db: Session) -> None:
    sync_source(db, "granola")


@job("sync_keep", minutes=_s.slow_sync_interval_min)
def sync_keep_job(db: Session) -> None:
    sync_source(db, "keep")
