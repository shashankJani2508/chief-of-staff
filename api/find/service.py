"""FIND operations shared by the command handlers and the HTTP routes (no LLM in find_rows)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from api.find.index import document_to_item
from api.find.search import search_documents
from api.models import Document, RecentSearch
from api.schemas import ItemsResult

RECENT_KEEP = 5


def remember_search(db: Session, query: str) -> None:
    """Keep the last 5 searches (encrypted column)."""
    q = query.strip()[:200]
    if not q:
        return
    for old in db.scalars(select(RecentSearch)):
        if old.text == q:
            db.delete(old)
    db.add(RecentSearch(text=q))
    db.flush()
    keep = db.scalars(select(RecentSearch.id).order_by(RecentSearch.created_at.desc(), RecentSearch.id.desc())
                      .limit(RECENT_KEEP)).all()
    db.execute(delete(RecentSearch).where(RecentSearch.id.not_in(keep)))


def recent_searches(db: Session) -> list[str]:
    rows = db.scalars(select(RecentSearch).order_by(RecentSearch.created_at.desc(), RecentSearch.id.desc())
                      .limit(RECENT_KEEP)).all()
    return [r.text for r in rows]


def find_rows(
    db: Session, query: str, *, doc_ids: list[int] | None = None, filters: dict[str, Any] | None = None,
    limit: int = 10,
) -> ItemsResult:
    hits = search_documents(db, query, limit=limit, doc_ids=doc_ids, filters=filters)
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_([h.document_id for h in hits])))}
    items = [document_to_item(docs[h.document_id]) for h in hits if h.document_id in docs]
    return ItemsResult(items=items, empty_text=None if items else f'Nothing matched "{query.strip()}".')


def pack_doc_ids(db: Session, pack_key: str | None) -> list[int] | None:
    if not pack_key:
        return None
    try:
        from api.revise.packs import pack_document_ids
    except ImportError:
        return None
    return list(pack_document_ids(db, pack_key))
