"""Daily brief at 08:00 IST (PROMPT 3 Step D), including the Monday "Week ahead" digest.

No-repeat rule (Case 4): each Monday stores week_ahead_ids {item id: due iso}. The next Monday skips
an item that was in last Monday's set unless its due date changed (then it shows with the changed
dot). Today and Overdue always show because they need action.
Idempotent: briefs.brief_date is unique and the push uses a dedupe key per date.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Brief, Item
from api.remind.clock import ist_today, now_utc
from api.remind.today import collect, row
from api.scheduler import job
from api.schemas import ItemOut, Section

log = logging.getLogger("cos.brief")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def summary_text(deadlines: int, events: int, tasks: int) -> str:
    parts = [_plural(n, w) for n, w in ((deadlines, "deadline"), (events, "event"), (tasks, "task")) if n]
    return "Today: " + " · ".join(parts) if parts else "Nothing due today."


def _last_monday_ids(db: Session, day: date) -> dict[str, str]:
    prev = db.scalars(
        select(Brief).where(Brief.is_monday.is_(True), Brief.brief_date < day).order_by(Brief.brief_date.desc())
    ).first()
    return dict(prev.week_ahead_ids or {}) if prev else {}


def build_brief(db: Session, day: date | None = None, *, now: datetime | None = None) -> dict[str, Any]:
    """Sections + summary for a day. Pure read: saving is save_brief()'s job."""
    now = now or now_utc()
    day = day or ist_today(now)
    b = collect(db, now, day=day)
    today_deadlines = [i for i in b.today if i.kind == "deadline" and i.removed_at is None]
    events = [i for i in b.today if i.kind == "event"]
    tasks = [i for i in b.today if i.kind == "task"]
    sections: list[Section] = []

    def add(key: str, title: str, items: list[ItemOut], tone: str = "default") -> None:
        if items:
            sections.append(Section(key=key, title=title, items=items, tone=tone))  # type: ignore[arg-type]

    add("overdue", "Overdue", [row(db, i, now, overdue=True) for i in b.overdue], "warning")
    add("deadlines", "Deadlines today", [row(db, i, now, today_section=True) for i in today_deadlines])
    add("events", "Calendar today", [row(db, i, now, today_section=True) for i in events])
    add("tasks", "Tasks today", [row(db, i, now, today_section=True) for i in tasks])
    add("coming_up", "Coming up", [row(db, i, now) for i in b.coming_up])
    week_ids: dict[str, str] = {}
    is_monday = day.weekday() == 0
    if is_monday:
        prev = _last_monday_ids(db, day)
        shown: list[ItemOut] = []
        for i in b.week:
            assert i.due_at is not None
            key, due_iso = str(i.id), i.due_at.isoformat()
            week_ids[key] = due_iso
            if key in prev and prev[key] == due_iso:
                continue  # already in last Monday's Week ahead, unchanged
            shown.append(row(db, i, now, changed=key in prev or None))
        add("week_ahead", "Week ahead", shown)
    summary = summary_text(len(today_deadlines), len(events), len(tasks))
    return {
        "date": day.isoformat(),
        "is_monday": is_monday,
        "summary": summary,
        "counts": {"deadlines": len(today_deadlines), "events": len(events), "tasks": len(tasks),
                   "overdue": len(b.overdue)},
        "sections": [s.model_dump(mode="json") for s in sections],
        "week_ahead_ids": week_ids,
    }


def save_brief(db: Session, content: dict[str, Any]) -> Brief:
    day = date.fromisoformat(content["date"])
    item_ids = sorted({it["id"] for s in content["sections"] for it in s["items"]})
    values = {"is_monday": content["is_monday"], "content": content, "item_ids": item_ids,
              "week_ahead_ids": content["week_ahead_ids"]}
    db.execute(insert(Brief).values(brief_date=day, created_at=now_utc(), **values)
               .on_conflict_do_nothing(index_elements=["brief_date"]))
    brief = db.scalars(select(Brief).where(Brief.brief_date == day)).one()
    for k, v in values.items():
        setattr(brief, k, v)
    return brief


def send_daily_brief(db: Session, *, now: datetime | None = None) -> bool:
    """The 08:00 job. Returns False when today's brief was already sent (restart/overlap safe)."""
    from api.push import send_push

    now = now or now_utc()
    day = ist_today(now)
    existing = db.scalars(select(Brief).where(Brief.brief_date == day)).first()
    if existing is not None and existing.sent_at is not None:
        return False
    content = build_brief(db, day, now=now)
    brief = save_brief(db, content)
    sent = send_push(db, dedupe_key=f"brief:{day.isoformat()}", title=content["summary"], url="/today")
    brief.sent_at = now
    log.info("brief saved date=%s pushed=%s", day.isoformat(), sent)
    return sent


def send_brief_now(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    """Settings → "Send today's brief now": rebuild, save, push under a distinct dedupe key."""
    from api.push import send_push

    now = now or now_utc()
    content = build_brief(db, ist_today(now), now=now)
    brief = save_brief(db, content)
    sent = send_push(db, dedupe_key=f"brief:{content['date']}:now:{now.isoformat()}", title=content["summary"],
                     url="/today")
    brief.sent_at = brief.sent_at or now
    return {"summary": content["summary"], "sent": sent, "date": content["date"]}


def brief_list_rows(db: Session) -> list[ItemOut]:
    from api.remind.clock import fmt_datetime
    from api.schemas import DescField, Description

    out = []
    for b in db.scalars(select(Brief).order_by(Brief.brief_date.desc()).limit(60)):
        d = b.brief_date
        fields = [DescField(label="Date", value=f"{d.day} {d.strftime('%b %Y')}")]
        if b.sent_at:
            fields.append(DescField(label="Sent", value=fmt_datetime(b.sent_at)))
        out.append(ItemOut(id=f"brief_{d.isoformat()}", kind="brief", title=str(b.content.get("summary", "Brief")),
                           meta=f"{d.day} {d.strftime('%b')}", description=Description(fields=fields)))
    return out


def get_brief(db: Session, day: date) -> dict[str, Any] | None:
    b = db.scalars(select(Brief).where(Brief.brief_date == day)).first()
    return None if b is None else dict(b.content)


def items_of(db: Session, ids: list[str]) -> list[Item]:
    return list(db.scalars(select(Item).where(Item.id.in_(ids)))) if ids else []


@job("daily_brief", cron={"hour": get_settings().brief_hour_ist, "minute": get_settings().brief_minute_ist})
def daily_brief_job(db: Session) -> None:
    send_daily_brief(db)
