"""Nexus catalogue + schedule sync for the Courses tab (fake client, no live calls)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import REPO_ROOT
from api.models.revise import Course, CourseSession
from api.sources import nexus_courses as nc

LIST = {"courses": [
    {"id": "c1", "title": "AI with Mihirr Sose", "term": "Term 2", "instructor": "Mihirr Sose",
     "instructorLinkedIn": "https://linkedin.test/m", "type": "core", "startDate": "2026-10-21",
     "endDate": "2026-12-01"},
    {"id": "c2", "title": "Startup Leader", "term": "Term 2", "type": "Business Acumen"},
]}


def event(eid: str, course: str, start: str, **kw: Any) -> dict[str, Any]:
    return {"id": eid, "title": course, "course": course, "type": "session", "status": "scheduled",
            "cancelled": False, "start": start, "end": start.replace("10:00", "11:30"), "room": "Room 4",
            "meetingLink": None, "attendanceRequired": True, "notes": None, "attachments": [], **kw}


class Client:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.calls: list[tuple[str, Any]] = []

    def call(self, tool: str, args: dict[str, Any] | None = None) -> Any:
        self.calls.append((tool, args))
        if tool == "list_courses":
            return LIST
        # Like the real server: get_schedule takes only `from` / `to` (ISO 8601 with offset), <= 62 days.
        assert tool == "get_schedule" and set(args or {}) <= {"from", "to", "query"}, args
        lo = datetime.fromisoformat(str((args or {})["from"]))
        hi = datetime.fromisoformat(str((args or {})["to"]))
        assert lo.utcoffset() == timedelta(hours=5, minutes=30) and 0 < (hi - lo).days <= 62
        return {"events": self.events}


def test_catalogue_creates_and_upgrades_tag_course(db: Session) -> None:
    db.add(Course(term="Term 2", name="AI with Mihirr Sose", aliases=[], source="tags"))
    db.flush()
    stats = nc.sync_catalogue(db, LIST["courses"])
    assert stats == {"created": 1, "upgraded": 1, "updated": 0}
    rows = {c.name: c for c in db.scalars(select(Course))}
    assert len(rows) == 2  # no duplicate
    ai = rows["AI with Mihirr Sose"]
    assert (ai.source, ai.nexus_id, ai.kind, ai.instructor) == ("nexus", "c1", "core", "Mihirr Sose")
    assert ai.starts_on == date(2026, 10, 21) and ai.instructor_linkedin == "https://linkedin.test/m"
    assert rows["Startup Leader"].kind == "other"
    assert nc.sync_catalogue(db, LIST["courses"])["updated"] == 2  # idempotent


def test_schedule_keeps_only_course_events_and_handles_cancelled(db: Session) -> None:
    nc.sync_catalogue(db, LIST["courses"])
    evs = [
        event("e1", "AI with Mihirr Sose", "2026-10-28T10:00:00+05:30", notes="Covered RAG",
              attachments=[{"title": "Slides.pdf", "url": "https://x.test/s.pdf"}, "https://x.test/b.pdf"]),
        event("e2", "AI with Mihirr Sose", "2026-10-29T10:00:00+05:30", status="cancelled", cancelled=True),
        event("e3", "Building Time", "2026-10-29T10:00:00+05:30"),
    ]
    client = Client(evs)
    stats = nc.sync_schedule(db, client, today=date(2026, 10, 31))
    assert stats["sessions"] == 2 * stats["windows"] and stats["ignored"] == stats["windows"]
    rows = {s.nexus_event_id: s for s in db.scalars(select(CourseSession))}
    assert set(rows) == {"e1", "e2"}
    assert rows["e1"].notes == "Covered RAG" and rows["e1"].starts_at.hour == 4  # 10:00 IST = 04:30 UTC
    assert rows["e1"].attachments == [{"title": "Slides.pdf", "url": "https://x.test/s.pdf"},
                                      {"title": "b.pdf", "url": "https://x.test/b.pdf"}]
    assert rows["e2"].cancelled is True and rows["e2"].status == "cancelled"
    assert nc.sync_schedule(db, client, today=date(2026, 10, 31))["windows"] >= 1
    assert db.scalars(select(CourseSession)).all().__len__() == 2  # idempotent


def test_windows_are_at_most_62_days_and_cover_the_range() -> None:
    cs = [Course(term="T", name="a", starts_on=date(2026, 8, 10), ends_on=date(2026, 12, 18))]
    wins = nc.schedule_windows(cs, date(2026, 10, 31))
    assert wins[0][0] == date(2026, 8, 10) and wins[-1][1] == date(2026, 12, 25)
    assert all((b - a).days + 1 <= 62 for a, b in wins) and len(wins) == 3
    assert nc.schedule_windows([], date(2026, 10, 31))[0][0] == date(2026, 9, 1)


def test_out_of_time_resumes_and_flags_partial(db: Session) -> None:
    nc.sync_catalogue(db, LIST["courses"])
    skipped = Client([])
    stats = nc.sync_schedule(db, skipped, budget_s=-1.0, today=date(2026, 10, 31))
    assert stats["remaining"] >= 1 and stats["windows"] == 0 and skipped.calls == []
    nc._set_setting(db, nc.PARTIAL_KEY, True)
    db.commit()
    from api import cron

    assert "sync_nexus_courses" in cron._unfinished_sync_jobs()
    again = Client([])
    done = nc.sync_schedule(db, again, today=date(2026, 10, 31))
    assert done["remaining"] == 0 and done["windows"] == stats["remaining"]


def test_migrations_have_no_drift(_database: str) -> None:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "api" / "migrations"))
    cfg.attributes["database_url"] = _database
    command.check(cfg)
