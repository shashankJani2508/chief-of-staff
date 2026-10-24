"""HTTP routes: FIND (search rows, recent searches, document hide/restore/tags, manual source sync).

Delete = hide in this app only: dismiss sets documents.dismissed_at; nothing is touched at the source.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete

from api.deps import DB, User
from api.find.index import document_to_item
from api.find.service import find_rows, recent_searches, remember_search
from api.models import DOC_TYPES, SOURCE_TYPES, Document, RecentSearch, utcnow
from api.schemas import ItemOut, ItemsResult

log = logging.getLogger("cos.routes.find")

router = APIRouter(prefix="/api")


@router.get("/find", response_model=ItemsResult)
def find(
    db: DB, _: User, q: str = "", source: str | None = None, doc_type: str | None = None,
    course: str | None = None, term: str | None = None,
) -> ItemsResult:
    if not q.strip():
        return ItemsResult(items=[], empty_text=None)
    filters: dict[str, Any] = {"source_type": source, "doc_type": doc_type, "course": course, "term": term}
    result = find_rows(db, q, filters=filters)
    remember_search(db, q)
    db.commit()
    return result


@router.get("/find/recent", response_model=list[str])
def get_recent(db: DB, _: User) -> list[str]:
    return recent_searches(db)


@router.delete("/find/recent")
def clear_recent(db: DB, _: User) -> dict[str, bool]:
    db.execute(delete(RecentSearch))
    db.commit()
    return {"ok": True}


def _doc(db: DB, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Not found")
    return doc


@router.post("/documents/{doc_id}/dismiss", response_model=ItemOut)
def dismiss(doc_id: int, db: DB, _: User) -> ItemOut:
    doc = _doc(db, doc_id)
    if doc.dismissed_at is None:
        doc.dismissed_at = utcnow()
    db.commit()
    return document_to_item(doc)


@router.post("/documents/{doc_id}/restore", response_model=ItemOut)
def restore(doc_id: int, db: DB, _: User) -> ItemOut:
    doc = _doc(db, doc_id)
    doc.dismissed_at = None
    db.commit()
    return document_to_item(doc)


class TagsIn(BaseModel):
    course: str | None = None
    term: str | None = None
    project: str | None = None
    doc_type: str | None = None


@router.patch("/documents/{doc_id}/tags", response_model=ItemOut)
def set_tags(doc_id: int, body: TagsIn, db: DB, _: User) -> ItemOut:
    if body.doc_type is not None and body.doc_type not in DOC_TYPES:
        raise HTTPException(status_code=422, detail="Unknown document type")
    doc = _doc(db, doc_id)
    doc.course = (body.course or "").strip()[:160] or None
    doc.term = (body.term or "").strip()[:32] or None
    doc.project = (body.project or "").strip()[:160] or None
    if body.doc_type is not None:
        doc.doc_type = body.doc_type
    doc.tags_locked = True  # Shashank's fix always wins over the AI
    db.commit()
    return document_to_item(doc)


@router.post("/sources/{source_type}/sync")
def sync_now(source_type: str, db: DB, _: User) -> dict[str, Any]:
    if source_type not in SOURCE_TYPES:
        raise HTTPException(status_code=404, detail="Unknown source")
    try:
        from api.find.sync import sync_source  # owned by find-sources
    except ImportError:
        raise HTTPException(status_code=501, detail="Sync is not available yet") from None
    ok = bool(sync_source(db, source_type))
    db.commit()
    return {"ok": ok, "source": source_type}
