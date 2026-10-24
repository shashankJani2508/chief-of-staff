"""Item bookkeeping + one-line rows for remind (deadlines, events, tasks).

Item.payload is what the description shows ({fields, links, history, note, ...}, see
api.items_service.item_to_out). History is written twice on purpose: an ItemEvent row (the audit
trail) and payload["history"] (what the closed-by-default description renders).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from api.models import Item, ItemEvent
from api.remind.clock import fmt_datetime, fmt_due, now_utc
from api.schemas import DescField, DescHistory, DescLink, Description, ItemOut


def add_history(
    db: Session, item: Item, event_type: str, text: str, *, detail: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> None:
    now = now or now_utc()
    if item.id is None:
        db.flush()
    db.add(ItemEvent(item_id=item.id, event_type=event_type, detail=detail, created_at=now))
    payload = dict(item.payload or {})
    payload["history"] = [*payload.get("history", []), {"at": now.isoformat(), "text": text}]
    item.payload = payload


def set_note(item: Item, note: str | None) -> None:
    payload = dict(item.payload or {})
    payload["note"] = note
    item.payload = payload


def _fallback_item_to_out(item: Item, now: datetime | None) -> ItemOut:
    p = item.payload or {}
    desc = Description(
        fields=[DescField(**f) for f in p.get("fields", [])],
        links=[DescLink(**lk) for lk in p.get("links", [])],
        history=[DescHistory(at=datetime.fromisoformat(h["at"]), text=h["text"]) for h in p.get("history", [])],
        tags=list(p.get("tags", [])),
        note=p.get("note"),
    )
    return ItemOut(
        id=str(item.id), kind=item.kind,  # type: ignore[arg-type]
        title=item.title,
        meta=item.meta or (fmt_due(item.due_at, now) if item.due_at else None),
        due_at=item.due_at, description=desc,
        dismiss_url=f"/api/items/{item.id}/dismiss", restore_url=f"/api/items/{item.id}/restore",
    )


def item_row(
    item: Item, *, meta: str | None = None, now: datetime | None = None, reminder: str | None = None,
    changed: bool | None = None, overdue: bool = False,
) -> ItemOut:
    """One line: icon (kind) + title + one meta. Everything else in the description."""
    try:
        from api.items_service import item_to_out

        out = item_to_out(item, now=now)
    except ImportError:
        out = _fallback_item_to_out(item, now)
    desc = out.description.model_copy(deep=True)
    if reminder and not any(f.label == "Reminder" for f in desc.fields):
        desc.fields.append(DescField(label="Reminder", value=reminder))
    if item.due_at and item.kind in ("deadline", "task") and not any(f.label == "Due" for f in desc.fields):
        desc.fields.insert(0, DescField(label="Due", value=fmt_datetime(item.due_at)))
    update: dict[str, Any] = {
        "description": desc,
        "changed": item.changed_at is not None if changed is None else changed,
        "overdue": overdue,
        "fixture": item.source_type == "fixture",
        "dismiss_url": out.dismiss_url or f"/api/items/{item.id}/dismiss",
        "restore_url": out.restore_url or f"/api/items/{item.id}/restore",
    }
    if meta is not None:
        update["meta"] = meta
    return out.model_copy(update=update)
