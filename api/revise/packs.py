"""Revision packs per course (PROMPT 4 Steps B and E).

A pack is every non-dismissed, non-deleted document tagged with the course (its name, aliases or a
course merged into it) in that term, grouped in a FIXED order with empty groups hidden. Deleting a
row in a pack hides it in that pack only (pack_hidden), never in FIND and never at the source.

Caching: pack_cache["course:<id>"] stores the rendered PackResult with docs_hash = sha256 over the
pack's (doc id, content hash) pairs, its hidden set and the course names. The pack (and its one Key
points LLM call) is rebuilt only when that hash changes; otherwise the cached copy is returned.
timing_ms records build_ms and first_row_ms (time until the first group of rows was ready).
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from api.models import Document
from api.models.revise import Course, PackCache, PackHidden
from api.scheduler import job
from api.schemas import ItemOut, PackResult, Section

log = logging.getLogger("cos.revise")

# Fixed group order (Key points, when present, is always placed first).
GROUPS: list[tuple[str, str, tuple[str | None, ...]]] = [
    ("pre_reads", "Pre-reads", ("pre_read",)),
    ("case_briefs", "Case briefs", ("case_brief",)),
    ("session_notes", "Session notes", ("session_notes", "meeting_notes")),
    ("slides", "Slides", ("slides",)),
    ("my_notes", "My notes", ("personal_note",)),
    ("assignments", "Assignments & submissions", ("assignment", "submission")),
    ("emails", "Emails", ("email",)),
    ("other", "Other", ()),  # everything else
]
_SESSION_RE = re.compile(r"\b(session|week|class|lecture)\s*[-#]?\s*(\d{1,2})\b", re.IGNORECASE)


class PackNotFound(LookupError):
    pass


def group_key(doc: Document) -> str:
    dt = doc.doc_type
    if dt is None and doc.source_type == "gmail":
        dt = "email"
    for key, _, types in GROUPS:
        if dt in types:
            return key
    return "other"


def session_label(doc: Document) -> tuple[str, int] | None:
    m = _SESSION_RE.search(doc.title or "")
    return (f"{m.group(1).capitalize()} {int(m.group(2))}", int(m.group(2))) if m else None


def _sort_key(doc: Document) -> tuple[int, float, float]:
    sess = session_label(doc)
    ts = doc.modified_at.timestamp() if doc.modified_at else 0.0
    return (0, float(sess[1]), ts) if sess else (1, ts, 0.0)


def hidden_ids(db: Session, pack_key: str) -> set[int]:
    return set(db.scalars(select(PackHidden.document_id).where(PackHidden.pack_key == pack_key)))


def docs_hash(docs: Sequence[Document], hidden: set[int], extra: str = "") -> str:
    h = hashlib.sha256(extra.encode())
    for d in sorted(docs, key=lambda d: d.id):
        h.update(f"{d.id}:{d.content_hash or ''}:{d.doc_type or ''};".encode())
    h.update(("hidden:" + ",".join(str(i) for i in sorted(hidden))).encode())
    return h.hexdigest()


def course_documents(db: Session, course: Course) -> list[Document]:
    from api.revise.catalogue import course_tag_names

    names = course_tag_names(db, course)
    q = (
        select(Document)
        .where(func.lower(Document.course).in_(names), func.lower(Document.term) == course.term.lower(),
               Document.dismissed_at.is_(None), Document.deleted_at.is_(None))
        .options(selectinload(Document.passages))
    )
    return list(db.scalars(q))


def pack_row(doc: Document, pack_key: str) -> ItemOut:
    from api.find.index import document_to_item

    item = document_to_item(doc)
    sess = session_label(doc)
    if sess:
        item.meta = sess[0]
    elif doc.modified_at is not None:
        from api.dates import fmt_day

        item.meta = fmt_day(doc.modified_at)
    item.dismiss_url = f"/api/revise/packs/{pack_key}/hide/{doc.id}"
    item.restore_url = f"/api/revise/packs/{pack_key}/unhide/{doc.id}"
    return item


def grouped_sections(docs: Sequence[Document], pack_key: str, started: float,
                     timing: dict[str, int]) -> list[Section]:
    buckets: dict[str, list[Document]] = {k: [] for k, _, _ in GROUPS}
    for d in docs:
        buckets[group_key(d)].append(d)
    sections: list[Section] = []
    for key, title, _ in GROUPS:
        members = sorted(buckets[key], key=_sort_key)
        if not members:
            continue
        sections.append(Section(key=key, title=title, items=[pack_row(d, pack_key) for d in members]))
        timing.setdefault("first_row_ms", int((time.monotonic() - started) * 1000))
    return sections


def read_cache(db: Session, pack_key: str, want_hash: str | None) -> PackResult | None:
    row = db.scalars(select(PackCache).where(PackCache.pack_key == pack_key)).first()
    if row is None or (want_hash is not None and row.docs_hash != want_hash):
        return None
    if row.expires_at is not None and row.expires_at <= datetime.now(UTC):
        return None
    return PackResult.model_validate(row.content)


def write_cache(db: Session, pack_key: str, kind: str, result: PackResult, hash_: str,
                expires_at: datetime | None = None) -> None:
    row = db.scalars(select(PackCache).where(PackCache.pack_key == pack_key)).first()
    content: dict[str, Any] = result.model_dump(mode="json")
    if row is None:
        row = PackCache(pack_key=pack_key, kind=kind, content=content, docs_hash=hash_)
        db.add(row)
    row.content, row.docs_hash, row.kind = content, hash_, kind
    row.built_at = datetime.now(UTC)
    row.build_ms = result.timing_ms.get("build_ms")
    row.expires_at = expires_at
    db.flush()


def build_course_pack(db: Session, course_id: int, *, force: bool = False) -> PackResult:
    started = time.monotonic()
    course = db.get(Course, course_id)
    if course is None:
        raise PackNotFound(course_id)
    if course.merged_into_id:
        course = db.get(Course, course.merged_into_id) or course
    pack_key = f"course:{course.id}"
    hidden = hidden_ids(db, pack_key)
    all_docs = course_documents(db, course)
    want = docs_hash(all_docs, hidden, extra=f"{course.term}|{course.name}")
    if not force:
        cached = read_cache(db, pack_key, want)
        if cached is not None:
            cached.timing_ms = {**cached.timing_ms, "cache_ms": int((time.monotonic() - started) * 1000)}
            log.info("pack cache hit key=%s", pack_key)
            return cached
    docs = [d for d in all_docs if d.id not in hidden]
    timing: dict[str, int] = {}
    sections = grouped_sections(docs, pack_key, started, timing)
    from api.revise.keypoints import cited_bullets

    ordered = sorted(docs, key=lambda d: (GROUPS.index(next(g for g in GROUPS if g[0] == group_key(d))),
                                          _sort_key(d)))
    bullets = cited_bullets(ordered, purpose="keypoints", topic=f"{course.term} · {course.name}")
    if bullets:
        sections.insert(0, Section(key="key_points", title=f"Key points ({len(bullets)})", items=bullets,
                                   collapsed=True))
    timing["build_ms"] = int((time.monotonic() - started) * 1000)
    timing.setdefault("first_row_ms", timing["build_ms"])
    result = PackResult(pack_key=pack_key, header=f"{course.term} · {course.name} · {len(docs)} items",
                        sections=sections, timing_ms=timing)
    write_cache(db, pack_key, "revise", result, want)
    log.info("pack built key=%s docs=%d keypoints=%d build_ms=%d first_row_ms=%d", pack_key, len(docs),
             len(bullets), timing["build_ms"], timing["first_row_ms"])
    return result


def pack_document_ids(db: Session, pack_key: str) -> list[int]:
    """Cross-feature contract: document ids in a pack (for "search inside this pack")."""
    hidden = hidden_ids(db, pack_key)
    if pack_key.startswith("course:"):
        try:
            course = db.get(Course, int(pack_key.split(":", 1)[1]))
        except ValueError:
            return []
        if course is None:
            return []
        return sorted(d.id for d in course_documents(db, course) if d.id not in hidden)
    cached = read_cache(db, pack_key, None)
    if cached is None:
        return []
    ids: set[int] = set()
    for s in cached.sections:
        for it in s.items:
            if it.id.startswith("doc_") and it.id[4:].isdigit() and int(it.id[4:]) not in hidden:
                ids.add(int(it.id[4:]))
    return sorted(ids)


def hide(db: Session, pack_key: str, document_id: int) -> None:
    if db.get(Document, document_id) is None:
        raise PackNotFound(document_id)
    if document_id not in hidden_ids(db, pack_key):
        db.add(PackHidden(pack_key=pack_key, document_id=document_id))
        db.flush()
    _drop_rendered_row(db, pack_key, document_id)


def unhide(db: Session, pack_key: str, document_id: int) -> None:
    for row in db.scalars(select(PackHidden).where(PackHidden.pack_key == pack_key,
                                                   PackHidden.document_id == document_id)):
        db.delete(row)
    db.flush()
    if pack_key.startswith("interview:"):
        # The interview cache holds rendered rows; drop it so the row comes back on the next open.
        for cache in db.scalars(select(PackCache).where(PackCache.pack_key == pack_key)):
            cache.expires_at = datetime.now(UTC)
        db.flush()


def _drop_rendered_row(db: Session, pack_key: str, document_id: int) -> None:
    """Interview packs are cached by company|role; remove a hidden row from the cached copy too."""
    if not pack_key.startswith("interview:"):
        return  # course packs re-hash on the hidden set
    row = db.scalars(select(PackCache).where(PackCache.pack_key == pack_key)).first()
    if row is None:
        return
    result = PackResult.model_validate(row.content)
    for s in result.sections:
        s.items = [i for i in s.items if i.id != f"doc_{document_id}"]
    result.sections = [s for s in result.sections if s.items]
    row.content = result.model_dump(mode="json")
    db.flush()


@job("revise_prebuild", minutes=30)
def prebuild_packs(db: Session) -> None:
    """Pre-build every course pack; unchanged packs are cache hits (hash only, no LLM call)."""
    from api.revise.catalogue import active_courses, rebuild_from_tags

    rebuild_from_tags(db)
    n = 0
    for c in active_courses(db):
        try:
            build_course_pack(db, c.id)
            n += 1
        except Exception as exc:  # one bad course never stops the others
            log.warning("prebuild failed course=%s type=%s", c.id, type(exc).__name__)
    log.info("prebuild done courses=%d", n)
