"""Turn an `Item` row into the one-line `ItemOut` the UI shows.

Every feature stores what an item's description shows in `Item.payload`
({fields, quotes, links, tags, history, note, actions}); this module is the single place that renders
it, so the one-line rule (title + at most one meta, everything else in the description) holds everywhere.
Malformed payload entries are skipped rather than failing the whole list.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, TypeVar, cast, get_args

from pydantic import BaseModel, ValidationError
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select

from api.dates import fmt_datetime, fmt_due
from api.models import Item, ItemEvent
from api.schemas import (
    DescField,
    DescHistory,
    DescLink,
    DescQuote,
    Description,
    ItemAction,
    ItemKind,
    ItemOut,
)

log = logging.getLogger("cos.items")

M = TypeVar("M", bound=BaseModel)
_KINDS = set(get_args(ItemKind))

SOURCE_LABELS = {
    "gmail": "Gmail",
    "drive": "Google Drive",
    "calendar": "Google Calendar",
    "keep": "Google Keep",
    "nexus": "Nexus",
    "granola": "Granola",
    "laptop": "Laptop folders",
    "app": "Chief of Staff",
    "fixture": "Fixture data",
}
FIXTURE_NOTE = "Fixture data (development only)"
_OVERDUE_KINDS = ("deadline", "task")
_EVENT_TEXT = {
    "first_seen": "First seen",
    "moved": "Due date moved",
    "removed": "Removed at the source",
    "restored": "Restored",
    "dismissed": "Deleted in this app",
    "completed": "Marked done",
}

def _parse_list(model: type[M], raw: Any) -> list[M]:
    out: list[M] = []
    for entry in raw if isinstance(raw, list) else []:
        try:
            out.append(model.model_validate(entry))
        except ValidationError:
            log.warning("skipped malformed payload entry model=%s", model.__name__)
    return out


def _events_history(item: Item) -> list[DescHistory]:
    """Change history from item_events, when the row is attached to a session."""
    try:
        session = sa_inspect(item).session
    except Exception:  # noqa: BLE001 (transient object: no history)
        return []
    if session is None or item.id is None:
        return []
    rows = session.scalars(
        select(ItemEvent).where(ItemEvent.item_id == item.id).order_by(ItemEvent.created_at)
    ).all()
    out: list[DescHistory] = []
    for ev in rows:
        detail = ev.detail or {}
        text = detail.get("text") if isinstance(detail, dict) else None
        if not text:
            text = _EVENT_TEXT.get(ev.event_type, ev.event_type.replace("_", " ").capitalize())
            if ev.event_type == "moved" and isinstance(detail, dict) and detail.get("from") and detail.get("to"):
                text = f"Moved from {detail['from']} to {detail['to']}"
        out.append(DescHistory(at=ev.created_at, text=str(text)))
    return out


def build_description(item: Item) -> Description:
    p: dict[str, Any] = item.payload if isinstance(item.payload, dict) else {}
    fields = _parse_list(DescField, p.get("fields"))
    if not any(f.label == "Source" for f in fields):
        fields.insert(0, DescField(label="Source", value=SOURCE_LABELS.get(item.source_type, item.source_type)))
    history = _parse_list(DescHistory, p.get("history")) + _events_history(item)
    history.sort(key=lambda h: h.at)
    note = p.get("note") if isinstance(p.get("note"), str) else None
    if item.removed_at and not note:
        note = f"Removed at the source on {fmt_datetime(item.removed_at)}"
    if item.source_type == "fixture" and not note:
        note = FIXTURE_NOTE
    tags = [str(t) for t in p.get("tags", []) if isinstance(t, str | int)] if isinstance(p.get("tags"), list) else []
    return Description(
        fields=fields,
        quotes=_parse_list(DescQuote, p.get("quotes")),
        links=_parse_list(DescLink, p.get("links")),
        tags=tags,
        history=history,
        note=note,
        actions=_parse_list(ItemAction, p.get("actions")),
    )


def item_to_out(item: Item, *, now: datetime | None = None) -> ItemOut:
    now = now or datetime.now(UTC)
    kind = cast(ItemKind, item.kind if item.kind in _KINDS else "note")
    meta = item.meta or (fmt_due(item.due_at, now) if item.due_at else None)
    overdue = bool(
        item.due_at and item.kind in _OVERDUE_KINDS and item.completed_at is None and item.due_at < now
    )
    return ItemOut(
        id=str(item.id),
        kind=kind,
        title=(item.title or "").splitlines()[0][:200] if item.title else "(untitled)",
        meta=meta,
        due_at=item.due_at,
        changed=item.changed_at is not None,
        overdue=overdue,
        fixture=item.source_type == "fixture",
        description=build_description(item),
        dismiss_url=f"/api/items/{item.id}/dismiss",
        restore_url=f"/api/items/{item.id}/restore",
    )
