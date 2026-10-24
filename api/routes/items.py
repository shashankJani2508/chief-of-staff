"""HTTP routes: list items, delete (= hide in this app only) and restore, and the Deleted items list.

Dismiss only sets `dismissed_at`; nothing is ever changed at the source, and syncs never clear it,
so a deleted item never comes back. The remind feature's hooks (cancel / re-arm reminders) run in
the same transaction when that feature is installed.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dates import fmt_datetime, fmt_day
from api.deps import DB, User
from api.items_service import item_to_out
from api.models import Document, Draft, Item, utcnow
from api.schemas import DescField, Description, ItemOut

log = logging.getLogger("cos.items")

router = APIRouter()


def _get_item(db: Session, item_id: uuid.UUID) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


def _remind_hook(name: str, db: Session, item: Item) -> None:
    try:
        from api.remind import reminders
    except ImportError:
        return
    fn = getattr(reminders, name, None)
    if fn is not None:
        fn(db, item)


@router.get("/api/items")
def list_items(user: User, db: DB, kind: str | None = None, include_dismissed: bool = False) -> list[ItemOut]:
    q = select(Item)
    if kind:
        q = q.where(Item.kind == kind)
    if not include_dismissed:
        q = q.where(Item.dismissed_at.is_(None))
    q = q.order_by(Item.due_at.asc().nulls_last(), Item.created_at.desc())
    now = utcnow()
    return [item_to_out(i, now=now) for i in db.scalars(q)]


@router.post("/api/items/{item_id}/dismiss")
def dismiss_item(item_id: uuid.UUID, user: User, db: DB) -> ItemOut:
    item = _get_item(db, item_id)
    if item.dismissed_at is None:
        item.dismissed_at = utcnow()
        _remind_hook("on_item_dismissed", db, item)
    db.commit()
    log.info("item dismissed id=%s", item.id)
    return item_to_out(item)


@router.post("/api/items/{item_id}/restore")
def restore_item(item_id: uuid.UUID, user: User, db: DB) -> ItemOut:
    item = _get_item(db, item_id)
    if item.dismissed_at is not None:
        item.dismissed_at = None
        _remind_hook("on_item_restored", db, item)
    db.commit()
    log.info("item restored id=%s", item.id)
    return item_to_out(item)


def _deleted_field(at: datetime) -> DescField:
    return DescField(label="Deleted", value=fmt_datetime(at))


def _document_out(doc: Document) -> ItemOut:
    try:
        from api.find.index import document_to_item

        out: ItemOut = document_to_item(doc)
        out.description.fields.append(_deleted_field(doc.dismissed_at or utcnow()))
    except ImportError:
        out = ItemOut(
            id=f"doc_{doc.id}", kind="file", title=doc.title or "(untitled)",
            description=Description(fields=[_deleted_field(doc.dismissed_at or utcnow())]),
        )
    out.meta = f"Deleted {fmt_day(doc.dismissed_at or utcnow())}"
    out.dismiss_url = None
    out.restore_url = f"/api/documents/{doc.id}/restore"
    return out


def _draft_out(d: Draft) -> ItemOut:
    at = d.dismissed_at or utcnow()
    return ItemOut(
        id=f"draft_{d.id}", kind="draft", title=d.subject or "(no subject)", meta=f"Deleted {fmt_day(at)}",
        description=Description(fields=[DescField(label="To", value=d.to_addr or "Not set"), _deleted_field(at)]),
        restore_url=f"/api/drafts/{d.id}/restore",
    )


@router.get("/api/items/dismissed")
def list_dismissed(user: User, db: DB) -> list[ItemOut]:
    now = utcnow()
    rows: list[tuple[datetime, ItemOut]] = []
    for item in db.scalars(select(Item).where(Item.dismissed_at.is_not(None))):
        out = item_to_out(item, now=now)
        assert item.dismissed_at is not None
        out.meta = f"Deleted {fmt_day(item.dismissed_at, now)}"
        out.description.fields.append(_deleted_field(item.dismissed_at))
        out.dismiss_url = None
        rows.append((item.dismissed_at, out))
    for doc in db.scalars(select(Document).where(Document.dismissed_at.is_not(None))):
        rows.append((doc.dismissed_at or now, _document_out(doc)))
    for draft in db.scalars(select(Draft).where(Draft.dismissed_at.is_not(None))):
        rows.append((draft.dismissed_at or now, _draft_out(draft)))
    rows.sort(key=lambda r: r[0], reverse=True)
    return [out for _, out in rows]


def dismissed_counts(db: Session) -> dict[str, Any]:
    """Counts for Settings (no content)."""
    return {
        "items": len(list(db.scalars(select(Item.id).where(Item.dismissed_at.is_not(None))))),
        "documents": len(list(db.scalars(select(Document.id).where(Document.dismissed_at.is_not(None))))),
        "drafts": len(list(db.scalars(select(Draft.id).where(Draft.dismissed_at.is_not(None))))),
    }
