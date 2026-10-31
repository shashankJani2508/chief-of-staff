"""The FIND index: upsert documents + passages, mark source deletions, render rows, embedding backfill.

Every connector (Drive, Gmail, Granola, Keep, laptop helper, fixtures) writes through
`upsert_document`, so the rules live in one place:
- content hash over passage locations + texts; unchanged -> metadata update only (no LLM, no embed)
- changed -> passages replaced, embedded (NULL when the privacy policy blocks it), AI description
  regenerated (skipped when blocked)
- `dismissed_at` is never cleared here (deleted items never come back on the next sync)
- `tags_locked` (Shashank's "Fix tags") always wins over the AI
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from api.config import get_settings
from api.embeddings import get_embedder
from api.find import blind
from api.llm import LLMError, PersonalDataBlocked
from api.models import Document, Passage, Setting, utcnow
from api.parsing import ParsedPassage
from api.scheduler import job
from api.schemas import DescField, DescLink, Description, ItemAction, ItemOut
from api.sources.base import DocumentRef

log = logging.getLogger("cos.find.index")

IST = ZoneInfo("Asia/Kolkata")

_DEFAULT_TYPE = {"gmail": "email", "granola": "meeting_notes", "keep": "personal_note"}
_TYPE_LABEL = {
    "cv": "CV", "pre_read": "Pre-read", "case_brief": "Case brief", "session_notes": "Session notes",
    "slides": "Slides", "assignment": "Assignment", "submission": "Submission",
    "data_sheet": "Data sheet", "email": "Email", "meeting_notes": "Meeting notes",
    "personal_note": "Note", "interview_notes": "Interview notes", "other": "Other",
}


def content_hash(passages: list[ParsedPassage]) -> str:
    h = hashlib.sha256()
    for p in passages:
        h.update(p.location.encode())
        h.update(b"\x1e")
        h.update(p.text.encode())
        h.update(b"\x1f")
    return h.hexdigest()


def _embed(items: list[tuple[str, str]], *, personal: bool) -> list[list[float]] | None:
    if not items:
        return []
    try:
        embedder = get_embedder()
        vectors = embedder.embed_documents(items, personal=personal)
        if len(vectors) != len(items):
            # Seen live with gemini-embedding-2: a batched call returned fewer vectors than inputs.
            # Fall back to one call per passage rather than mis-assigning vectors.
            log.warning("embed count mismatch got=%d want=%d; retrying one by one", len(vectors), len(items))
            vectors = [v for it in items for v in embedder.embed_documents([it], personal=personal)[:1]]
        return vectors if len(vectors) == len(items) else None
    except PersonalDataBlocked:
        return None
    except LLMError as exc:
        log.warning("embed failed type=%s", type(exc).__name__)
        return None


def _describe(doc: Document, passages: list[ParsedPassage], *, personal: bool) -> None:
    from api.find.describe import describe

    text = "\n".join(p.text for p in passages)
    try:
        out = describe(doc.title, text, personal=personal)
    except PersonalDataBlocked:
        return
    except LLMError as exc:
        log.info("describe skipped doc=%s type=%s", doc.id, type(exc).__name__)
        return
    doc.ai_description = out.description
    doc.described_hash = doc.content_hash
    if not doc.tags_locked:
        doc.doc_type = out.doc_type
        doc.course, doc.term, doc.project = out.course, out.term, out.project


def upsert_document(db: Session, ref: DocumentRef, passages: list[ParsedPassage], *, personal: bool) -> Document:
    blind.ensure_search_key(db)
    doc = db.scalars(
        select(Document).where(Document.source_type == ref.source_type, Document.source_id == ref.source_id)
    ).first()
    if doc is None:
        doc = Document(source_type=ref.source_type, source_id=ref.source_id, title=ref.title, tags_locked=False)
        db.add(doc)
    old_title = doc.title if doc.id is not None else None  # None: a new document (no index to refresh)
    old_about = doc.ai_description
    doc.title = ref.title
    doc.path = ref.path
    doc.link = ref.link
    doc.mime = ref.mime
    doc.modified_at = ref.modified_at
    doc.extra = dict(ref.extra) if ref.extra else None
    doc.deleted_at = None  # it exists at the source again; dismissed_at is deliberately untouched
    if not doc.tags_locked and doc.doc_type is None:
        doc.doc_type = _DEFAULT_TYPE.get(ref.source_type)

    new_hash = content_hash(passages)
    changed = new_hash != doc.content_hash
    if changed:
        doc.content_hash = new_hash
        doc.passages.clear()
        db.flush()
        vectors = _embed([(ref.title, p.text) for p in passages], personal=personal)
        for i, p in enumerate(passages):
            doc.passages.append(
                Passage(location=p.location, text=p.text, position=p.position,
                        embedding=vectors[i] if vectors else None)
            )
        db.flush()
        if doc.described_hash != new_hash:
            _describe(doc, passages, personal=personal)
        blind.refresh_document(db, doc)  # blind keyword index of every new passage (title + description too)
    elif doc.title != old_title or doc.ai_description != old_about:
        blind.refresh_document(db, doc)
    db.flush()
    _invalidate_bm25()
    return doc


def mark_deleted(db: Session, source_type: str, source_id: str) -> None:
    """Removed at the source: hide from search but keep the row (and its dismissed state)."""
    doc = db.scalars(
        select(Document).where(Document.source_type == source_type, Document.source_id == source_id)
    ).first()
    if doc is not None and doc.deleted_at is None:
        doc.deleted_at = utcnow()
        db.flush()
        _invalidate_bm25()


def _invalidate_bm25() -> None:
    from api.find import bm25

    bm25.invalidate()


# ---- rendering ----------------------------------------------------------------------------------


def _ist(dt: datetime) -> datetime:
    return dt.astimezone(IST)


def fmt_short(dt: datetime) -> str:
    try:
        from api.dates import fmt_day

        return str(fmt_day(dt))
    except ImportError:  # router's api/dates.py not there yet
        d = _ist(dt)
        return f"{d.day} {d:%b}"


def fmt_full(dt: datetime) -> str:
    try:
        from api.dates import fmt_datetime

        return str(fmt_datetime(dt))
    except ImportError:
        d = _ist(dt)
        return f"{d.day} {d:%b %Y}, {d:%I:%M %p}".replace(", 0", ", ")


def doc_kind(doc: Document) -> str:
    if doc.source_type == "gmail" or doc.doc_type == "email":
        return "email"
    if doc.source_type == "granola" or doc.doc_type == "meeting_notes":
        return "meeting"
    if doc.source_type == "keep" or doc.doc_type == "personal_note":
        return "note"
    return "file"


def document_to_item(doc: Document) -> ItemOut:
    kind = doc_kind(doc)
    meta = None
    if doc.modified_at is not None:
        short = fmt_short(doc.modified_at)
        meta = short if kind in ("email", "meeting", "note") else f"edited {short}"
    fields: list[DescField] = []
    if doc.path:
        fields.append(DescField(label="Where", value=doc.path))
    if doc.ai_description:
        fields.append(DescField(label="About", value=doc.ai_description))
    if doc.doc_type:
        fields.append(DescField(label="Type", value=_TYPE_LABEL.get(doc.doc_type, doc.doc_type)))
    extra = doc.extra or {}
    if extra.get("from"):
        fields.append(DescField(label="From", value=str(extra["from"])))
    if doc.modified_at is not None:
        fields.append(DescField(label="Modified", value=fmt_full(doc.modified_at)))
    links: list[DescLink] = []
    if doc.source_type == "laptop":
        links.append(DescLink(label="On your laptop", laptop_path=doc.path))
    elif doc.link:
        label = {"drive": "Open in Drive", "gmail": "Open in Gmail", "granola": "Open in Granola",
                 "keep": "Open in Keep"}.get(doc.source_type, "Open")
        links.append(DescLink(label=label, url=doc.link))
    tags = [t for t in (doc.term, doc.course, doc.project) if t]
    fixture = doc.source_type == "fixture"
    actions: list[ItemAction] = []
    if kind == "email" and doc.source_type in ("gmail", "fixture"):
        # The trailing space leaves the cursor ready for the instruction ("/draft doc_7 saying ...").
        actions.append(ItemAction(label="Draft reply", command=f"/draft doc_{doc.id} "))
        if doc.link:
            actions.append(ItemAction(label="Open in Gmail", href=doc.link))
    return ItemOut(
        id=f"doc_{doc.id}",
        kind=kind,  # type: ignore[arg-type]
        title=doc.title,
        meta=meta,
        fixture=fixture,
        description=Description(
            fields=fields, links=links, tags=tags, actions=actions,
            note="Fixture data (development only)" if fixture else None,
        ),
        dismiss_url=f"/api/documents/{doc.id}/dismiss",
        restore_url=f"/api/documents/{doc.id}/restore",
    )


# ---- embedding backfill + embedder guard --------------------------------------------------------


def check_embedder(db: Session) -> bool:
    """If the embedder changed (vectors no longer comparable), null every embedding. Returns True if reset."""
    name = get_embedder().name
    row = db.get(Setting, "embedder_name")
    if row is None:
        db.add(Setting(key="embedder_name", value=name))
        db.flush()
        return False
    if row.value == name:
        return False
    db.execute(update(Passage).values(embedding=None))
    row.value = name
    db.flush()
    log.info("embedder changed; embeddings reset")
    return True


def backfill_embeddings(db: Session, *, batch: int = 100) -> int:
    """Embed passages that have no vector yet (e.g. after the data policy changed). Returns count."""
    check_embedder(db)
    rows = db.execute(
        select(Passage, Document.title, Document.source_type)
        .join(Document, Passage.document_id == Document.id)
        .where(Passage.embedding.is_(None), Document.deleted_at.is_(None))
        .limit(batch * 10)
    ).all()
    done = 0
    for i in range(0, len(rows), batch):
        chunk = rows[i : i + batch]
        for personal in (False, True):
            part = [(p, t) for p, t, st in chunk if (st != "fixture") == personal]
            vectors = _embed([(t, p.text) for p, t in part], personal=personal)
            if not vectors:
                continue
            for (p, _), v in zip(part, vectors, strict=True):
                p.embedding = v
                done += 1
    db.flush()
    log.info("embedding backfill count=%d", done)
    return done


def backfill_descriptions(db: Session, *, limit: int = 20) -> int:
    """Describe documents that have no AI description yet: real-source documents were skipped while
    GEMINI_DATA_POLICY was fixtures_only, so once it is "all" they are caught up here, `limit` per
    run (one fast LLM call each). `_describe` keeps tags_locked tags. Returns how many were described."""
    q = (select(Document)
         .where(Document.ai_description.is_(None), Document.deleted_at.is_(None),
                Document.dismissed_at.is_(None), Document.content_hash.is_not(None))
         .order_by(Document.modified_at.desc().nulls_last(), Document.id))
    if not get_settings().personal_data_to_llm_allowed:
        q = q.where(Document.source_type == "fixture")  # real text never goes out under fixtures_only
    done = 0
    for doc in db.scalars(q.limit(limit)).all():
        passages = [ParsedPassage(p.location, p.text, p.position) for p in
                    sorted(doc.passages, key=lambda p: p.position)]
        if not passages:
            continue
        _describe(doc, passages, personal=doc.source_type != "fixture")
        if doc.ai_description is not None:
            done += 1
            blind.refresh_document(db, doc)  # the description is part of every passage's keyword index
    db.flush()
    if done:
        _invalidate_bm25()  # descriptions feed the title/description boost
    log.info("description backfill count=%d", done)
    return done


@job("embedding_backfill", minutes=30)
def _backfill_job(db: Session) -> None:
    backfill_embeddings(db)
    backfill_descriptions(db)


@job(blind.JOB_ID, minutes=30)
def _reindex_search_job(db: Session) -> None:
    """Resumable, time-budgeted fill of the blind keyword index (flag `search_index_partial`)."""
    blind.reindex_pending(db)
