"""Google Calendar, read-only here (PROMPT 3): today's and the next few days' events for Today + brief.

Call verified against the installed discovery document (googleapiclient calendar.v3.json):
events.list(calendarId, timeMin, timeMax, singleEvents, orderBy="startTime", maxResults, pageToken);
timeMin/timeMax are RFC3339 with offset; orderBy=startTime requires singleEvents=True.
Event fields used: id, summary, status, start/end {dateTime | date}, location, htmlLink.
Docs: https://developers.google.com/workspace/calendar/api/v3/reference/events/list
Events are never written here (writing is PROMPT 5, after Confirm) and never become deadlines.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Item
from api.remind.clock import IST, fmt_time, ist_day_bounds, ist_today, now_utc
from api.scheduler import job
from api.sources.base import flag_enabled, run_source_sync

log = logging.getLogger("cos.calendar")

DAYS_AHEAD = 4  # today + the brief's 3-day "coming up" window
MAX_PAGES = 10


def _parse_when(obj: dict[str, Any]) -> tuple[datetime | None, bool]:
    if obj.get("dateTime"):
        return datetime.fromisoformat(str(obj["dateTime"]).replace("Z", "+00:00")), True
    if obj.get("date"):
        d = date.fromisoformat(str(obj["date"]))
        return datetime.combine(d, datetime.min.time(), tzinfo=IST), False
    return None, False


def _payload(ev: dict[str, Any], start: datetime, end: datetime | None, timed: bool) -> dict[str, Any]:
    fields = [{"label": "Source", "value": "Google Calendar"}]
    if timed:
        fields.append({"label": "Time", "value": f"{fmt_time(start)}–{fmt_time(end)}" if end else fmt_time(start)})
    if ev.get("location"):
        fields.append({"label": "Where", "value": str(ev["location"])[:300]})
    links = [{"label": "Open in Google Calendar", "url": ev["htmlLink"]}] if ev.get("htmlLink") else []
    return {"fields": fields, "links": links}


def apply_events(
    db: Session, events: list[dict[str, Any]], window: tuple[datetime, datetime], *, source_type: str = "calendar",
    now: datetime | None = None,
) -> dict[str, int]:
    """Upsert events in a window; events in the window that are no longer returned get removed_at."""
    now = now or now_utc()
    stats = {"upserted": 0, "removed": 0}
    seen: set[str] = set()
    existing = {
        i.source_id: i for i in db.scalars(select(Item).where(Item.source_type == source_type, Item.kind == "event"))
    }
    for ev in events:
        if ev.get("status") == "cancelled" or not ev.get("id"):
            continue
        start, timed = _parse_when(ev.get("start") or {})
        if start is None:
            continue
        end, _ = _parse_when(ev.get("end") or {})
        sid = str(ev["id"])
        seen.add(sid)
        item = existing.get(sid)
        if item is None:
            item = Item(kind="event", source_type=source_type, source_id=sid, title="")
            db.add(item)
        item.title = (str(ev.get("summary") or "(No title)"))[:300]
        item.due_at = start
        item.meta = None if timed else "All day"
        item.payload = _payload(ev, start, end, timed)
        item.removed_at = None
        stats["upserted"] += 1
    lo, hi = window
    for sid, item in existing.items():
        if sid not in seen and item.removed_at is None and item.due_at and lo <= item.due_at < hi:
            item.removed_at = now  # gone from Calendar: hidden from Today (kept for history)
            stats["removed"] += 1
    return stats


def fetch_events(db: Session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    from api.google_client import google_service

    svc = google_service(db, "calendar", "v3")
    out: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(MAX_PAGES):
        resp = svc.events().list(
            calendarId=get_settings().calendar_id, timeMin=start.isoformat(), timeMax=end.isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=250, pageToken=token,
        ).execute()
        out.extend(resp.get("items", []))
        token = resp.get("nextPageToken")
        if not token:
            break
    return out


def sync_calendar(db: Session, now: datetime | None = None) -> bool:
    if not flag_enabled("calendar"):
        return False
    now = now or now_utc()
    start, _ = ist_day_bounds(ist_today(now))
    end = start + timedelta(days=DAYS_AHEAD)

    def _run(s: Session) -> dict[str, Any]:
        from api.google_client import GoogleNotConnected

        try:
            events = fetch_events(s, start, end)
        except GoogleNotConnected:
            return {"skipped": "google_not_connected"}  # quiet: Settings shows "Connect Google"
        return apply_events(s, events, (start, end), now=now)

    return run_source_sync(db, "calendar", _run)


@job("sync_calendar", minutes=15)
def sync_calendar_job(db: Session) -> None:
    sync_calendar(db)
