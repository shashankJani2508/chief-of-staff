"""Today tab (PROMPT 3 Step E): Overdue (warning, only if non-empty, first), Today, Coming up, and
Week ahead on Mondays. Shared with the daily brief so both always agree on what is due.

Rules: dismissed items never show; completed tasks never show; deadlines removed on Nexus still show
(with the note in the description) but are never counted as overdue; events come only from Calendar
(or fixtures) and never become deadlines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.models import Item, Source
from api.remind.clock import (
    fmt_day,
    fmt_due,
    fmt_time,
    ist_at,
    ist_day_bounds,
    ist_today,
    ist_week_bounds,
    now_utc,
)
from api.remind.reminders import reminder_label
from api.remind.render import item_row
from api.schemas import ItemOut, Section
from api.sources.base import flag_enabled

COMING_UP_DAYS = 3
DUE_KINDS = ("deadline", "task")


@dataclass
class Buckets:
    overdue: list[Item] = field(default_factory=list)
    today: list[Item] = field(default_factory=list)  # deadlines + tasks + events, by time
    coming_up: list[Item] = field(default_factory=list)
    week: list[Item] = field(default_factory=list)  # Mon-Sun deadlines (only filled on Mondays)


def _course_of(item: Item) -> str:
    return str((item.payload or {}).get("course") or "")


def _dateless(item: Item) -> bool:
    """A due date without a time: date-only tasks and date-only (e.g. Nexus) deadlines."""
    return item.kind in DUE_KINDS and (item.payload or {}).get("has_time") is False


def collect(db: Session, now: datetime, *, day: date | None = None, course: str | None = None) -> Buckets:
    day = day or ist_today(now)
    start, end = ist_day_bounds(day)
    horizon = end + timedelta(days=COMING_UP_DAYS)
    q = select(Item).where(
        Item.kind.in_((*DUE_KINDS, "event")),
        Item.dismissed_at.is_(None),
        Item.completed_at.is_(None),
        Item.due_at.is_not(None),
        or_(Item.due_at < horizon, Item.kind == "deadline"),
    ).order_by(Item.due_at)
    b = Buckets()
    week_start, week_end = ist_week_bounds(day)
    for item in db.scalars(q):
        due = item.due_at
        assert due is not None
        if course and course.lower() not in _course_of(item).lower():
            continue
        if item.kind == "event":
            if item.removed_at is None and start <= due < end:
                b.today.append(item)
            continue
        if _dateless(item):
            due = due + timedelta(days=1) - timedelta(seconds=1)  # date-only: due by the end of the day
        if due < now and due < end:
            if item.removed_at is None:
                b.overdue.append(item)
        elif start <= due < end:
            b.today.append(item)
        elif end <= due < horizon:
            b.coming_up.append(item)
        if day.weekday() == 0 and item.kind == "deadline" and item.removed_at is None and week_start <= due < week_end:
            b.week.append(item)
    return b


def row(db: Session, item: Item, now: datetime, *, today_section: bool = False, overdue: bool = False,
        changed: bool | None = None) -> ItemOut:
    assert item.due_at is not None
    if item.kind == "event" and item.meta:
        meta = item.meta  # "All day"
    elif _dateless(item):
        meta = "Today" if today_section else fmt_day(item.due_at, now)
    elif today_section:
        meta = fmt_time(item.due_at)
    else:
        meta = fmt_due(item.due_at, now)
    return item_row(item, meta=meta, now=now, reminder=reminder_label(db, item, now), changed=changed,
                    overdue=overdue)


def today_sections(
    db: Session, now: datetime | None = None, *, day: date | None = None, course: str | None = None,
) -> list[Section]:
    now = now or now_utc()
    b = collect(db, now, day=day, course=course)
    sections: list[Section] = []
    if b.overdue:
        sections.append(Section(key="overdue", title="Overdue", tone="warning",
                                items=[row(db, i, now, overdue=True) for i in b.overdue]))
    title = "Today" if day in (None, ist_today(now)) else fmt_day(ist_at(day or ist_today(now), 12), now)
    sections.append(Section(key="today", title=title, items=[row(db, i, now, today_section=True) for i in b.today]))
    sections.append(Section(key="coming_up", title="Coming up", items=[row(db, i, now) for i in b.coming_up]))
    if b.week:
        sections.append(Section(key="week_ahead", title="Week ahead", items=[row(db, i, now) for i in b.week]))
    return sections


def today_payload(db: Session, now: datetime | None = None, *, day: date | None = None,
                  course: str | None = None) -> dict[str, object]:
    sources = {s.type: s for s in db.scalars(select(Source).where(Source.type.in_(("nexus", "calendar"))))}
    synced = [s.last_success_at for s in sources.values() if s.last_success_at]
    nexus = sources.get("nexus")
    if not flag_enabled("nexus"):
        status = "Not connected yet: access method awaiting approval (docs/NEXUS.md)"
    elif nexus and nexus.last_error:
        status = nexus.last_error
    else:
        status = "ok"
    return {
        "sections": [s.model_dump(mode="json") for s in today_sections(db, now, day=day, course=course)],
        "synced_at": max(synced).isoformat() if synced else None,
        "nexus": {"enabled": flag_enabled("nexus"), "status": status},
    }
