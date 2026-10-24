"""HTTP routes for remind: Today tab, tasks, briefs, upcoming reminders (docs/ARCHITECTURE.md)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from api.deps import DB, User
from api.models import Item
from api.remind import brief as brief_mod
from api.remind.clock import fmt_date, fmt_datetime, fmt_due, now_utc
from api.remind.reminders import is_date_only, upcoming
from api.remind.tasks import capture, complete_task
from api.remind.today import today_payload
from api.schemas import AddedResult, DescField, Description, ItemOut

router = APIRouter(prefix="/api")


@router.get("/today")
def get_today(
    db: DB, user: User, course: str | None = None, date_: Annotated[str | None, Query(alias="date")] = None,
)  -> dict[str, Any]:
    day = None
    if date_:
        try:
            day = date.fromisoformat(date_)
        except ValueError as exc:
            raise HTTPException(400, "date must be YYYY-MM-DD") from exc
    return today_payload(db, day=day, course=course or None)


@router.post("/today/refresh")
def refresh_today(db: DB, user: User) -> dict[str, Any]:
    from api.sources.calendar import sync_calendar
    from api.sources.nexus import sync_nexus

    sync_nexus(db)
    sync_calendar(db)
    db.commit()
    return today_payload(db)


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    due_text: str | None = Field(default=None, max_length=120)


@router.post("/tasks")
def add_task(body: TaskIn, db: DB, user: User) -> AddedResult:
    result = capture(db, body.title, when_text=body.due_text or None)
    db.commit()
    return result


@router.post("/tasks/{item_id}/complete")
def complete(item_id: uuid.UUID, db: DB, user: User) -> dict[str, bool]:
    item = db.get(Item, item_id)
    if item is None or item.kind != "task":
        raise HTTPException(404, "task not found")
    complete_task(db, item)
    db.commit()
    return {"completed": True}


@router.get("/briefs")
def list_briefs(db: DB, user: User) -> list[ItemOut]:
    return brief_mod.brief_list_rows(db)


@router.post("/briefs/send-now")
def send_now(db: DB, user: User) -> dict[str, Any]:
    out = brief_mod.send_brief_now(db)
    db.commit()
    return out


@router.get("/briefs/{day}")
def get_brief(day: date, db: DB, user: User) -> dict[str, Any]:
    content = brief_mod.get_brief(db, day)
    if content is None:
        raise HTTPException(404, "no brief for that date")
    return content


@router.get("/reminders/upcoming")
def upcoming_reminders(db: DB, user: User) -> list[ItemOut]:
    now = now_utc()
    rows = []
    for r, item in upcoming(db, 5):
        fields = [DescField(label="Reminder", value=fmt_datetime(r.fire_at))]
        if item.due_at:
            due = f"{fmt_date(item.due_at)} (no time given)" if is_date_only(item) else fmt_datetime(item.due_at)
            fields.append(DescField(label="Due", value=due))
        rows.append(ItemOut(id=f"reminder_{r.id}", kind=item.kind, title=item.title,  # type: ignore[arg-type]
                            meta=fmt_due(r.fire_at, now), due_at=item.due_at, fixture=item.source_type == "fixture",
                            description=Description(fields=fields)))
    return rows
