"""Reminders (PROMPT 3 Step C): a push 60 minutes before every deadline and every timed task.

Why it can never double-send: (1) the job runs under the scheduler's advisory lock, (2) rows are
claimed with SELECT ... FOR UPDATE SKIP LOCKED, (3) status flips to "sent" in the same transaction as
the push, and (4) api.push.send_push has a unique dedupe key per reminder id.

Date-only deadlines (a due date but no time, e.g. from a Nexus snapshot; payload["has_time"] is
False and due_at is 00:00 IST of the due day) get one "date_only" reminder on the due day at the
time in the Setting row "dateonly_reminder_time" ("HH:MM", 24-hour IST; default 09:00). They count
as due until the end of that day.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Item, Reminder, Setting
from api.remind.clock import fmt_due, fmt_time, ist_at, now_utc, to_ist
from api.scheduler import job

log = logging.getLogger("cos.remind")

LEAD = timedelta(minutes=60)
REMINDABLE_KINDS = ("deadline", "task")
DATEONLY_TIME_KEY = "dateonly_reminder_time"  # Setting key: "HH:MM" (IST, 24-hour)
DEFAULT_DATEONLY_TIME = time(9, 0)


def _late_grace() -> timedelta:
    # A run that comes more than two intervals after fire_at means the server was down: say "(late)".
    return timedelta(minutes=2 * get_settings().reminder_interval_min)


def task_at_time_push_enabled(db: Session) -> bool:
    row = db.get(Setting, "task_at_time_push")
    return bool(row and row.value is True)  # default off (open question for Shashank)


def dateonly_reminder_time(db: Session) -> time:
    """When a date-only deadline is reminded on its due day (IST). Setting "dateonly_reminder_time"
    holds "HH:MM"; missing or malformed -> 09:00."""
    row = db.get(Setting, DATEONLY_TIME_KEY)
    if row is not None and isinstance(row.value, str):
        try:
            hh, mm = row.value.strip().split(":")
            return time(int(hh), int(mm))
        except ValueError:
            log.warning("bad %s setting; using default", DATEONLY_TIME_KEY)
    return DEFAULT_DATEONLY_TIME


def is_date_only(item: Item) -> bool:
    return item.kind == "deadline" and (item.payload or {}).get("has_time") is False


def dateonly_fire_at(db: Session, item: Item) -> datetime:
    assert item.due_at is not None
    t = dateonly_reminder_time(db)
    return ist_at(to_ist(item.due_at).date(), t.hour, t.minute)


def due_cutoff(item: Item) -> datetime:
    """The moment the item stops being "upcoming": due_at, or the end of the IST day if date-only."""
    assert item.due_at is not None
    if is_date_only(item):
        return ist_at(to_ist(item.due_at).date() + timedelta(days=1), 0)
    return item.due_at


def is_active(item: Item) -> bool:
    return item.dismissed_at is None and item.removed_at is None and item.completed_at is None


def _ensure(db: Session, item: Item, kind: str, fire_at: datetime) -> Reminder | None:
    existing = db.scalars(
        select(Reminder).where(Reminder.item_id == item.id, Reminder.fire_at == fire_at)
    ).first()
    if existing is not None:
        if existing.status == "cancelled":
            existing.status = "pending"  # restored item: the same reminder comes back
        return existing
    rid = db.execute(
        insert(Reminder)
        .values(item_id=item.id, kind=kind, fire_at=fire_at, status="pending", created_at=now_utc())
        .on_conflict_do_nothing(constraint="uq_reminders_item_fire")
        .returning(Reminder.id)
    ).scalar()
    return db.get(Reminder, rid) if rid is not None else None


def schedule_for_item(db: Session, item: Item, *, now: datetime | None = None) -> list[Reminder]:
    """Create the T-60 (and optional at-time) reminder. First seen < 60 min before due -> push now."""
    now = now or now_utc()
    if item.kind not in REMINDABLE_KINDS or item.due_at is None or not is_active(item):
        return []
    if item.kind == "task" and (item.payload or {}).get("has_time") is False:
        return []
    if due_cutoff(item) <= now:
        return []  # already due: shown as overdue, never reminded
    out: list[Reminder] = []
    if is_date_only(item):
        r = _ensure(db, item, "date_only", dateonly_fire_at(db, item))
        if r is not None:
            out.append(r)
            if r.status == "pending" and r.fire_at <= now:
                _send(db, r, item, now, late=False)
        return out
    r = _ensure(db, item, "t_minus_60", item.due_at - LEAD)
    if r is not None:
        out.append(r)
        if r.status == "pending" and r.fire_at <= now:
            _send(db, r, item, now, late=False)
    if item.kind == "task" and task_at_time_push_enabled(db):
        at = _ensure(db, item, "at_time", item.due_at)
        if at is not None:
            out.append(at)
    return out


def cancel_for_item(db: Session, item: Item) -> int:
    count = 0
    for r in db.scalars(select(Reminder).where(Reminder.item_id == item.id, Reminder.status == "pending")):
        r.status = "cancelled"
        count += 1
    return count


def on_item_dismissed(db: Session, item: Item) -> None:
    """Called by core-api's dismiss route inside the same transaction."""
    cancel_for_item(db, item)


def on_item_restored(db: Session, item: Item, *, now: datetime | None = None) -> None:
    """Called by core-api's restore route: recreate reminders if the due time is still ahead."""
    schedule_for_item(db, item, now=now)


def reminder_text(item: Item, now: datetime, *, kind: str = "t_minus_60", late: bool = False) -> str:
    assert item.due_at is not None
    if kind == "at_time":
        return f"Now: {item.title}"
    if kind == "date_only":
        return f"Due today: {item.title}" + (" (late)" if late else "")
    minutes = math.ceil((item.due_at - now).total_seconds() / 60)
    lead = "Due in 1 hour" if minutes >= 55 else f"Due in {max(minutes, 1)} min"
    text = f"{lead}: {item.title} · {fmt_time(item.due_at)}"
    return text + " (late)" if late else text


def _send(db: Session, r: Reminder, item: Item, now: datetime, *, late: bool) -> None:
    from api.push import send_push

    send_push(db, dedupe_key=f"reminder:{r.id}", title=reminder_text(item, now, kind=r.kind, late=late),
              url=f"/today?open={item.id}")
    r.status = "sent"
    r.sent_at = now


def check_reminders(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Send every pending reminder whose time has come. Safe to run twice or in parallel."""
    now = now or now_utc()
    # With a slow external timer (e.g. every 15 min on the free plan), send reminders that fall due before
    # the next tick now, so they arrive a little early instead of up to one interval late.
    early = timedelta(minutes=max(0, get_settings().reminder_early_min))
    stats = {"sent": 0, "late": 0, "cancelled": 0}
    rows = db.execute(
        select(Reminder, Item)
        .join(Item, Item.id == Reminder.item_id)
        .where(Reminder.status == "pending", Reminder.fire_at <= now + early)
        .order_by(Reminder.fire_at)
        .with_for_update(of=Reminder, skip_locked=True)
    ).all()
    for r, item in rows:
        expected_fire = None if item.due_at is None else (
            item.due_at if r.kind == "at_time"
            else (dateonly_fire_at(db, item) if is_date_only(item) else None) if r.kind == "date_only"
            else item.due_at - LEAD
        )
        if not is_active(item) or item.due_at is None or expected_fire != r.fire_at:
            r.status = "cancelled"
            stats["cancelled"] += 1
            continue
        if r.kind != "at_time" and due_cutoff(item) <= now:
            r.status = "cancelled"  # deadline passed while we were down: it shows as overdue instead
            stats["cancelled"] += 1
            continue
        if r.kind == "at_time" and now - item.due_at > _late_grace():
            r.status = "cancelled"
            stats["cancelled"] += 1
            continue
        late = now - r.fire_at > _late_grace()
        _send(db, r, item, now, late=late)
        stats["sent"] += 1
        stats["late"] += int(late)
    if any(stats.values()):
        log.info("reminders sent=%d late=%d cancelled=%d", stats["sent"], stats["late"], stats["cancelled"])
    return stats


@job("reminders", minutes=get_settings().reminder_interval_min)
def reminders_job(db: Session) -> None:
    check_reminders(db)


def upcoming(db: Session, limit: int = 5) -> list[tuple[Reminder, Item]]:
    rows = db.execute(
        select(Reminder, Item)
        .join(Item, Item.id == Reminder.item_id)
        .where(Reminder.status == "pending", Item.dismissed_at.is_(None), Item.removed_at.is_(None),
               Item.completed_at.is_(None))
        .order_by(Reminder.fire_at)
        .limit(limit)
    ).all()
    return [(r, i) for r, i in rows]


def reminder_label(db: Session, item: Item, now: datetime | None = None) -> str | None:
    """'Fri · 4:00 PM' for the next pending reminder of an item (description field)."""
    r = db.scalars(
        select(Reminder).where(Reminder.item_id == item.id, Reminder.status == "pending")
        .order_by(Reminder.fire_at)
    ).first()
    return None if r is None else fmt_due(r.fire_at, now)
