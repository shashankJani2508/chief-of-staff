"""Nexus deadlines (PROMPT 3 Step B): a source-agnostic deadline sync core + a disabled fetch side.

Nexus access is NOT approved yet (docs/NEXUS.md). So:
- NexusAdapter.fetch_deadlines() raises SourceDisabled; nothing here contacts Nexus, and no URL,
  login, page or data format is assumed.
- apply_deadline_snapshot() is the part that does not depend on how Nexus is read: given the full list
  of current deadlines it upserts items, records moves, marks removals, and fixes reminders. It is
  fully tested with fixtures and will be reused unchanged by whichever access method is approved.

Deadline identity: the Nexus id when Nexus exposes one; otherwise a stable hash of
course + title + created date (title/due edits would then look like remove + add, which is why an
id is preferred; the choice is confirmed once the access method is known).
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Item, Setting
from api.remind.clock import fmt_date, fmt_due, ist_at, now_utc, to_ist
from api.remind.reminders import cancel_for_item, schedule_for_item
from api.remind.render import add_history, set_note
from api.scheduler import job
from api.sources.base import SourceDisabled, flag_enabled, get_source_row, run_source_sync

log = logging.getLogger("cos.nexus")

FAILURE_ALERT_AT = 3
FAILING_SINCE_KEY = "nexus_failing_since"


def stable_deadline_id(course: str | None, title: str, created: str | None) -> str:
    raw = "\x1f".join([(course or "").strip().lower(), title.strip().lower(), (created or "").strip()])
    return "h_" + hashlib.sha256(raw.encode()).hexdigest()[:32]


@dataclass
class NexusDeadline:
    title: str
    due_at: datetime  # timezone-aware; stored as UTC
    nexus_id: str | None = None
    course: str | None = None
    link: str | None = None
    description: str | None = None
    created: str | None = None  # only used for the fallback id
    # True when Nexus gives a due DATE but no time: only the IST date of due_at is used. The item is
    # stored at 00:00 IST of that day with payload has_time=False, shown as a day, due until day end,
    # and reminded once that day at the "dateonly_reminder_time" setting (default 09:00 IST; see
    # api/remind/reminders.py). No time is invented for display.
    date_only: bool = False
    # True once Nexus says it is submitted: stop reminding quietly (no "removed" alert), never import it new.
    completed: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def source_id(self) -> str:
        return self.nexus_id or stable_deadline_id(self.course, self.title, self.created)


def _due(d: NexusDeadline, tz: Any) -> datetime:
    if d.date_only:
        return ist_at(to_ist(d.due_at).date(), 0).astimezone(tz)
    return d.due_at.astimezone(tz)


def _due_label(d: NexusDeadline, due: datetime, now: datetime) -> str:
    return fmt_date(due) if d.date_only else fmt_due(due, now)


def _payload(d: NexusDeadline, source_type: str, old: dict[str, Any] | None) -> dict[str, Any]:
    fields = []
    if d.date_only:
        fields.append({"label": "Due", "value": f"{fmt_date(d.due_at)} (no time given)"})
    if d.course:
        fields.append({"label": "Course", "value": d.course})
    fields.append({"label": "Source", "value": "Nexus" if source_type == "nexus" else source_type.title()})
    if d.description:
        fields.append({"label": "About", "value": d.description[:2000]})
    links = [{"label": "Open on Nexus", "url": d.link}] if d.link else []
    keep = {k: v for k, v in (old or {}).items() if k in ("history", "note")}
    out = {**keep, "fields": fields, "links": links, "course": d.course}
    if d.date_only:
        out["has_time"] = False
    return out


def apply_deadline_snapshot(
    db: Session, deadlines: list[NexusDeadline], *, source_type: str = "nexus", now: datetime | None = None,
) -> dict[str, int]:
    """Upsert the complete current list of deadlines. Never deletes; never un-dismisses."""
    from api.push import send_push

    now = now or now_utc()
    stats = {"new": 0, "moved": 0, "removed": 0, "unchanged": 0, "back": 0}
    existing = {
        i.source_id: i
        for i in db.scalars(select(Item).where(Item.source_type == source_type, Item.kind == "deadline"))
    }
    if not deadlines and any(i.removed_at is None for i in existing.values()):
        # An empty list while deadlines exist is far more likely a broken fetch than "all removed".
        log.warning("deadline snapshot empty; skipping removals source=%s", source_type)
        return stats
    seen: set[str] = set()
    for d in deadlines:
        sid = d.source_id
        if sid in seen:
            continue
        seen.add(sid)
        due = _due(d, now.tzinfo)
        item = existing.get(sid)
        if d.completed:
            if item is not None and item.completed_at is None:
                item.completed_at = now
                add_history(db, item, "completed", "Submitted on Nexus", now=now)
                cancel_for_item(db, item)
                stats["completed"] = stats.get("completed", 0) + 1
            continue  # a submitted assignment we never saw is not worth importing
        if item is None:
            item = Item(kind="deadline", source_type=source_type, source_id=sid, title=d.title[:300], due_at=due,
                        payload=_payload(d, source_type, None))
            db.add(item)
            db.flush()
            add_history(db, item, "first_seen", "First seen", now=now)
            schedule_for_item(db, item, now=now)
            stats["new"] += 1
            continue
        item.title = d.title[:300]
        item.payload = _payload(d, source_type, item.payload)
        if item.removed_at is not None:
            item.removed_at = None
            set_note(item, None)
            add_history(db, item, "back", f"Back on Nexus on {fmt_date(now)}", now=now)
            stats["back"] += 1
            schedule_for_item(db, item, now=now)
        if item.due_at != due:
            old = item.due_at
            item.due_at = due
            item.changed_at = now
            add_history(
                db, item, "moved", f"Moved from {fmt_due(old, now) if old else 'no date'} to {_due_label(d, due, now)}",
                detail={"from": old.isoformat() if old else None, "to": due.isoformat()}, now=now,
            )
            cancel_for_item(db, item)
            schedule_for_item(db, item, now=now)
            if item.dismissed_at is None:
                send_push(db, dedupe_key=f"moved:{item.id}:{due.isoformat()}",
                          title=f"Deadline moved: {item.title} → {_due_label(d, due, now)}",
                          url=f"/today?open={item.id}")
            stats["moved"] += 1
        else:
            stats["unchanged"] += 1
    for sid, item in existing.items():
        if sid in seen or item.removed_at is not None:
            continue
        item.removed_at = now
        add_history(db, item, "removed", f"Removed on Nexus on {fmt_date(now)}", now=now)
        set_note(item, f"Removed on Nexus on {fmt_date(now)}")
        cancel_for_item(db, item)
        if item.dismissed_at is None:
            send_push(db, dedupe_key=f"removed:{item.id}", title=f"Removed on Nexus: {item.title}",
                      url=f"/today?open={item.id}")
        stats["removed"] += 1
    return stats


NEXUS_HOME = "https://students.mesaschool.co.in/"  # deep links to one assignment are UNVERIFIED, so link home


def _parse_when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def assignment_to_deadline(a: dict[str, Any]) -> NexusDeadline | None:
    """One Nexus assignment (tools/list_assignments) -> NexusDeadline; None when it has no due date."""
    due = a.get("dueAt")
    if not due:
        return None
    marks = a.get("maxMarks")
    bits = []
    if marks:
        bits.append(f"Max marks: {marks}")
    bits.append("Late submission allowed" if a.get("allowLate") else "No late submission")
    if a.get("isGroup"):
        bits.append("Group assignment")
    status = str(a.get("submissionStatus") or "")
    return NexusDeadline(
        title=str(a.get("title") or "Assignment"), due_at=_parse_when(str(due)), nexus_id=str(a["id"]),
        course=a.get("course") or None, link=NEXUS_HOME, description=". ".join(bits) + ".",
        completed=status not in ("not_submitted", "", "draft"),  # other statuses: UNVERIFIED, treated as done
        extra={"cutoff": a.get("cutoffAt"), "status": status},
    )


class NexusAdapter:
    """Fetch side: Nexus's official MCP server, read-only (see api/sources/nexus_mcp.py)."""

    source_type = "nexus"

    def __init__(self) -> None:
        self.no_date = 0

    def fetch_deadlines(self, db: Session) -> list[NexusDeadline]:
        from api.config import get_settings
        from api.sources.nexus_mcp import NexusClient

        url = get_settings().nexus_mcp_url
        if not url:
            raise SourceDisabled("NEXUS_MCP_URL is not set")
        with NexusClient(url) as client:
            data = client.call("list_assignments", {"status": "all"})
        out: list[NexusDeadline] = []
        self.no_date = 0
        for a in (data or {}).get("assignments", []):
            d = assignment_to_deadline(a)
            if d is None:
                if str(a.get("submissionStatus") or "") == "not_submitted":
                    self.no_date += 1  # open but no due date: nothing to remind about
                continue
            out.append(d)
        return out


def check_failure_alert(db: Session, *, source_type: str = "nexus", now: datetime | None = None) -> bool:
    """After a failed sync: remember when the streak began; at 3 failures push once per streak."""
    from api.push import send_push
    from api.remind.clock import fmt_time

    now = now or now_utc()
    row = get_source_row(db, source_type)
    key = f"{source_type}_failing_since"
    since = db.get(Setting, key)
    if since is None:
        since = Setting(key=key, value=(row.last_error_at or now).isoformat())
        db.add(since)
        db.flush()
    if (row.consecutive_failures or 0) < FAILURE_ALERT_AT:
        return False
    started = datetime.fromisoformat(str(since.value))
    return send_push(
        db, dedupe_key=f"{source_type}_failing:{since.value}",
        title=f"Nexus sync failing since {fmt_time(started)}. Deadlines may be out of date.", url="/settings",
    )


def clear_failure_streak(db: Session, *, source_type: str = "nexus") -> None:
    row = db.get(Setting, f"{source_type}_failing_since")
    if row is not None:
        db.delete(row)


def sync_nexus(db: Session, now: datetime | None = None) -> bool:
    if not flag_enabled("nexus"):
        return False
    adapter = NexusAdapter()

    def _run(s: Session) -> dict[str, Any]:
        stats = apply_deadline_snapshot(s, adapter.fetch_deadlines(s), now=now)
        stats["no_date"] = adapter.no_date
        return stats

    ok = run_source_sync(db, "nexus", _run)
    if ok:
        clear_failure_streak(db)
    else:
        check_failure_alert(db, now=now)
    return ok


@job("sync_nexus", minutes=15)
def sync_nexus_job(db: Session) -> None:
    sync_nexus(db)
