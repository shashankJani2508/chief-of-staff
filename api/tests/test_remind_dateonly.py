"""Remind: Nexus snapshot deadlines with a date but no time -> reminded at 09:00 IST (setting
"dateonly_reminder_time") on the due day, shown as a day, due until the day ends."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Item, Notification, Reminder, Setting
from api.remind.clock import ist_at, to_ist
from api.remind.reminders import check_reminders, dateonly_reminder_time
from api.remind.today import collect, row
from api.sources.nexus import NexusDeadline, apply_deadline_snapshot

DUE_DAY = date(2026, 10, 30)  # Friday
NOW = ist_at(date(2026, 10, 26), 9, 0)


def _snapshot(db: Session, now=NOW) -> Item:  # type: ignore[no-untyped-def]
    d = NexusDeadline(title="FSA report", due_at=ist_at(DUE_DAY, 0), nexus_id="n1", date_only=True)
    apply_deadline_snapshot(db, [d], now=now)
    return db.scalars(select(Item).where(Item.source_id == "n1")).one()


def _reminders(db: Session, item: Item) -> list[Reminder]:
    return list(db.scalars(select(Reminder).where(Reminder.item_id == item.id)))


def test_default_reminder_at_9am_ist_on_due_day(db: Session) -> None:
    item = _snapshot(db)
    assert (item.payload or {}).get("has_time") is False
    assert to_ist(item.due_at).date() == DUE_DAY  # type: ignore[arg-type]
    (r,) = _reminders(db, item)
    assert r.kind == "date_only" and r.fire_at == ist_at(DUE_DAY, 9, 0)
    assert check_reminders(db, now=ist_at(DUE_DAY, 8, 59))["sent"] == 0
    assert check_reminders(db, now=ist_at(DUE_DAY, 9, 1))["sent"] == 1
    note = db.scalars(select(Notification).where(Notification.dedupe_key == f"reminder:{r.id}")).one()
    assert note.title == "Due today: FSA report"


def test_setting_changes_reminder_time(db: Session) -> None:
    db.add(Setting(key="dateonly_reminder_time", value="07:30"))
    db.flush()
    assert dateonly_reminder_time(db).hour == 7
    (r,) = _reminders(db, _snapshot(db))
    assert r.fire_at == ist_at(DUE_DAY, 7, 30)


def test_bad_setting_falls_back_to_default(db: Session) -> None:
    db.add(Setting(key="dateonly_reminder_time", value="nine"))
    db.flush()
    assert dateonly_reminder_time(db).hour == 9


def test_date_only_deadline_is_not_overdue_during_its_day(db: Session) -> None:
    item = _snapshot(db)
    noon = ist_at(DUE_DAY, 12, 0)
    b = collect(db, noon)
    assert item in b.today and item not in b.overdue
    out = row(db, item, noon, today_section=True)
    assert out.meta == "Today"
    due = next(f for f in out.description.fields if f.label == "Due")
    assert "no time given" in due.value
    assert item in collect(db, ist_at(DUE_DAY + (date(2026, 10, 31) - DUE_DAY), 1, 0)).overdue


def test_first_seen_after_reminder_time_pushes_now(db: Session) -> None:
    item = _snapshot(db, now=ist_at(DUE_DAY, 15, 0))
    (r,) = _reminders(db, item)
    assert r.status == "sent"
