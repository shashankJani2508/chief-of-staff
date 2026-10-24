"""Development fixtures for remind (only when settings.is_dev and settings.fixtures).

3 deadlines (later today, in 3 days with a "moved" history entry, overdue since yesterday), 2 events
today and 1 task tomorrow 11:00 IST. All rows are source_type="fixture" (the UI labels them) and are
upserted by source_id, so restarts never duplicate them. Times are re-anchored to "now" on each
start; dismissed fixtures stay dismissed.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Item
from api.remind.clock import fmt_due, ist_at, ist_today, now_utc
from api.remind.reminders import cancel_for_item, schedule_for_item
from api.remind.render import add_history
from api.startup import startup_hook

NOTE = "Fixture data (development only)"


def _specs(now: datetime) -> list[dict[str, Any]]:
    today = ist_today(now)
    later_today = ist_at(today, 23, 59) if now < ist_at(today, 22, 30) else now + timedelta(minutes=70)
    in3 = ist_at(today + timedelta(days=3), 17, 0)

    def dl(course: str) -> dict[str, Any]:
        return {"fields": [{"label": "Course", "value": course}, {"label": "Source", "value": "Fixture"}],
                "links": [], "course": course, "note": NOTE}

    return [
        {"sid": "remind:deadline:today", "kind": "deadline", "title": "Case 4 submission (fixture)",
         "due": later_today, "payload": dl("Strategy")},
        {"sid": "remind:deadline:in3", "kind": "deadline", "title": "FSA final report (fixture)", "due": in3,
         "payload": dl("Financial Statement Analysis"), "moved_from": in3 - timedelta(days=1)},
        {"sid": "remind:deadline:overdue", "kind": "deadline", "title": "Marketing reflection note (fixture)",
         "due": ist_at(today - timedelta(days=1), 23, 59), "payload": dl("Marketing")},
        {"sid": "remind:event:1", "kind": "event", "title": "Strategy class (fixture)", "due": ist_at(today, 10, 0),
         "payload": {"fields": [{"label": "Time", "value": "10:00 AM–11:30 AM"}], "note": NOTE}},
        {"sid": "remind:event:2", "kind": "event", "title": "Placement prep (fixture)", "due": ist_at(today, 15, 0),
         "payload": {"fields": [{"label": "Time", "value": "3:00 PM–4:00 PM"}], "note": NOTE}},
        {"sid": "remind:task:1", "kind": "task", "title": "Email Prof about extension (fixture)",
         "due": ist_at(today + timedelta(days=1), 11, 0), "payload": {"has_time": True, "note": NOTE}},
    ]


def seed_remind_fixtures(db: Session, now: datetime | None = None) -> int:
    now = now or now_utc()
    existing = {i.source_id: i for i in db.scalars(select(Item).where(Item.source_type == "fixture",
                                                                      Item.source_id.like("remind:%")))}
    for spec in _specs(now):
        item = existing.get(spec["sid"])
        if item is None:
            item = Item(kind=spec["kind"], source_type="fixture", source_id=spec["sid"], title=spec["title"],
                        due_at=spec["due"], payload=dict(spec["payload"]))
            db.add(item)
            db.flush()
            add_history(db, item, "first_seen", "First seen", now=now)
            if spec.get("moved_from"):
                item.changed_at = now
                add_history(db, item, "moved", f"Moved from {fmt_due(spec['moved_from'], now)} to "
                            f"{fmt_due(spec['due'], now)}", now=now)
        elif item.due_at != spec["due"]:
            item.due_at = spec["due"]  # re-anchor relative fixture times; no "moved" push for fixtures
            cancel_for_item(db, item)
        schedule_for_item(db, item, now=now)
    return len(_specs(now))


@startup_hook("fixtures_remind")
def fixtures_remind_hook(db: Session) -> None:
    s = get_settings()
    if s.is_dev and s.fixtures:
        seed_remind_fixtures(db)
