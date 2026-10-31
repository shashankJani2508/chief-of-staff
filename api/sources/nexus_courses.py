"""Nexus course catalogue + class schedule -> `courses` and `course_sessions` (the Courses tab).

Reads only, through api/sources/nexus_mcp.py (list_courses, get_schedule):
- catalogue: one Course per Nexus course (matched by nexus_id). A course that already exists from
  document tags (same term + name, source "tags") is upgraded in place, never duplicated.
- schedule: get_schedule accepts at most 62 days per call, so the term range is walked in windows.
  Only events whose `course` equals a Nexus course title become class sessions; generic events such as
  "Building Time" or "Open Office Hours" match no course and are ignored.
Time-budgeted and resumable like api/sources/nexus_content.py: a run that runs out of time keeps what it
saved and "nexus_courses_partial" tells the timer to continue at once.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Setting
from api.models.revise import Course, CourseSession
from api.revise.catalogue import initialism, normalise_term
from api.scheduler import job
from api.sources.base import flag_enabled

log = logging.getLogger("cos.nexus.courses")

SOURCE = "nexus"
PARTIAL_KEY = "nexus_courses_partial"
CURSOR_KEY = "nexus_courses_cursor"
WINDOW_DAYS = 62  # Nexus get_schedule limit per call
MAX_WINDOWS = 8
DEFAULT_LOOKBACK_DAYS = 60


def norm_title(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _date(raw: Any) -> date | None:
    try:
        return date.fromisoformat(str(raw)[:10]) if raw else None
    except ValueError:
        return None


def _dt(raw: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def kind_for(nexus_type: Any) -> str:
    return "core" if str(nexus_type or "").strip().lower() == "core" else "other"


# ---- catalogue ----------------------------------------------------------------------------------


def sync_catalogue(db: Session, courses: list[dict[str, Any]]) -> dict[str, int]:
    stats = {"created": 0, "upgraded": 0, "updated": 0}
    existing = list(db.scalars(select(Course)))
    by_nexus = {c.nexus_id: c for c in existing if c.nexus_id}
    for raw in courses:
        nid, title = str(raw.get("id") or ""), str(raw.get("title") or "").strip()[:160]
        if not nid or not title:
            continue
        term = normalise_term(str(raw.get("term") or "")) or "Other"
        course = by_nexus.get(nid)
        outcome = "updated"
        if course is None:
            course = next((c for c in existing if c.nexus_id is None and c.term.lower() == term.lower()
                           and c.name.lower() == title.lower()), None)
            outcome = "upgraded"
        if course is None:
            short = initialism(title)
            course = Course(term=term, name=title, aliases=[short] if short else [], source=SOURCE)
            db.add(course)
            existing.append(course)
            outcome = "created"
        course.nexus_id = nid
        if outcome != "updated":
            course.source = SOURCE
        course.instructor = (str(raw["instructor"])[:160] if raw.get("instructor") else None)
        course.instructor_linkedin = raw.get("instructorLinkedIn") or None
        course.kind = kind_for(raw.get("type"))
        course.starts_on, course.ends_on = _date(raw.get("startDate")), _date(raw.get("endDate"))
        by_nexus[nid] = course
        stats[outcome] += 1
    db.flush()
    return stats


# ---- schedule -----------------------------------------------------------------------------------


def schedule_windows(courses: list[Course], today: date) -> list[tuple[date, date]]:
    """<=62-day windows from the earliest course start (or 60 days back) to the latest end + 7 days."""
    starts = [c.starts_on for c in courses if c.starts_on]
    ends = [c.ends_on for c in courses if c.ends_on]
    first = min(starts) if starts else today - timedelta(days=DEFAULT_LOOKBACK_DAYS)
    last = (max(ends) if ends else today + timedelta(days=DEFAULT_LOOKBACK_DAYS)) + timedelta(days=7)
    windows: list[tuple[date, date]] = []
    cur = first
    while cur <= last and len(windows) < MAX_WINDOWS:
        end = min(cur + timedelta(days=WINDOW_DAYS - 1), last)
        windows.append((cur, end))
        cur = end + timedelta(days=1)
    return windows


def normalise_attachments(raw: Any) -> list[dict[str, str]]:
    """Nexus attachment shapes are UNVERIFIED (none seen live yet): accept dicts or bare URL strings."""
    out: list[dict[str, str]] = []
    for a in raw if isinstance(raw, list) else []:
        if isinstance(a, str) and a:
            out.append({"title": a.rsplit("/", 1)[-1] or a, "url": a})
        elif isinstance(a, dict):
            url = a.get("url") or a.get("link") or a.get("href")
            title = a.get("title") or a.get("name") or a.get("fileName") or (str(url).rsplit("/", 1)[-1] if url else "")
            if url and title:
                out.append({"title": str(title), "url": str(url)})
    return out


def upsert_events(db: Session, events: list[dict[str, Any]], by_title: dict[str, Course]) -> dict[str, int]:
    stats = {"sessions": 0, "ignored": 0}
    for ev in events:
        course = by_title.get(norm_title(ev.get("course")))
        start, end, eid = _dt(ev.get("start")), _dt(ev.get("end")), str(ev.get("id") or "")
        if course is None or start is None or not eid:
            stats["ignored"] += 1
            continue
        row = db.scalars(select(CourseSession).where(CourseSession.nexus_event_id == eid)).first()
        if row is None:
            row = CourseSession(nexus_event_id=eid, course_id=course.id)
            db.add(row)
        status = str(ev.get("status") or "scheduled")
        row.course_id = course.id
        row.title = str(ev.get("title") or course.name)
        row.starts_at, row.ends_at = start, end or start + timedelta(hours=1)
        row.room = (str(ev["room"])[:160] if ev.get("room") else None)
        row.meeting_link = ev.get("meetingLink") or None
        notes = str(ev.get("notes") or "").strip()
        row.notes = notes or None
        row.attachments = normalise_attachments(ev.get("attachments")) or None
        row.attendance_required = bool(ev.get("attendanceRequired"))
        row.cancelled = bool(ev.get("cancelled")) or status.lower().startswith("cancel")
        row.status = status[:16]
        stats["sessions"] += 1
    db.flush()
    return stats


def _cursor(db: Session) -> int:
    row = db.get(Setting, CURSOR_KEY)
    try:
        return int(row.value) if row is not None and row.value is not None else 0
    except (TypeError, ValueError):
        return 0


def _set_setting(db: Session, key: str, value: Any) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value


def sync_schedule(db: Session, client: Any, *, budget_s: float | None = None, clock: Any = time.monotonic,
                  today: date | None = None) -> dict[str, int]:
    deadline = clock() + (get_settings().sync_time_budget_s if budget_s is None else budget_s)
    courses = [c for c in db.scalars(select(Course).where(Course.nexus_id.is_not(None)))]
    by_title = {norm_title(c.name): c for c in courses}
    windows = schedule_windows(courses, today or datetime.now(UTC).date())
    start_at = _cursor(db)
    if start_at >= len(windows):
        start_at = 0
    stats = {"windows": 0, "sessions": 0, "ignored": 0, "remaining": 0}
    for i in range(start_at, len(windows)):
        if clock() > deadline:
            stats["remaining"] = len(windows) - i
            _set_setting(db, CURSOR_KEY, i)
            break
        lo, hi = windows[i]
        # get_schedule takes `from` / `to` (ISO 8601 with offset), at most 62 days; Mesa runs on India time.
        data = client.call("get_schedule", {
            "from": f"{lo.isoformat()}T00:00:00+05:30",
            "to": f"{(hi + timedelta(days=1)).isoformat()}T00:00:00+05:30",
        })
        part = upsert_events(db, list(data.get("events", [])), by_title)
        stats["windows"] += 1
        stats["sessions"] += part["sessions"]
        stats["ignored"] += part["ignored"]
    if stats["remaining"] == 0:
        _set_setting(db, CURSOR_KEY, 0)
    return stats


def sync_all(db: Session, client: Any, *, budget_s: float | None = None) -> dict[str, int]:
    cat = sync_catalogue(db, list(client.call("list_courses").get("courses", [])))
    sched = sync_schedule(db, client, budget_s=budget_s)
    return {**{f"catalogue_{k}": v for k, v in cat.items()}, **sched}


@job("sync_nexus_courses", minutes=60)
def sync_nexus_courses_job(db: Session) -> None:
    from api.sources.nexus_mcp import NexusClient

    url = get_settings().nexus_mcp_url
    if not flag_enabled(SOURCE) or not url:
        return
    with NexusClient(url) as client:
        stats = sync_all(db, client)
    _set_setting(db, PARTIAL_KEY, stats["remaining"] > 0)
    log.info("nexus courses sync windows=%d sessions=%d ignored=%d remaining=%d", stats["windows"],
             stats["sessions"], stats["ignored"], stats["remaining"])
