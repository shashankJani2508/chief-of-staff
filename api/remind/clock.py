"""IST time helpers for remind, delegating to api/dates.py (router builder's module) when it exists.

api/dates.py is the single owner of date parsing and IST formatting. It is written in parallel with
this feature, so every helper here imports it lazily and falls back to a small local implementation
of the same documented contract. Once api/dates.py is present, its behaviour wins everywhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def _dates() -> Any | None:
    try:
        import api.dates as d

        return d
    except ImportError:
        return None


def now_utc() -> datetime:
    return datetime.now(UTC)


def to_ist(dt: datetime) -> datetime:
    return dt.astimezone(IST)


def ist_today(now: datetime | None = None) -> date:
    return to_ist(now or now_utc()).date()


def ist_day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0, 0), tzinfo=IST)
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def ist_week_bounds(day: date) -> tuple[datetime, datetime]:
    monday = day - timedelta(days=day.weekday())
    start = datetime.combine(monday, time(0, 0), tzinfo=IST)
    return start.astimezone(UTC), (start + timedelta(days=7)).astimezone(UTC)


def ist_at(day: date, hour: int, minute: int = 0) -> datetime:
    """UTC datetime for an IST wall-clock time on a day."""
    return datetime.combine(day, time(hour, minute), tzinfo=IST).astimezone(UTC)


def fmt_time(dt: datetime) -> str:
    d = _dates()
    if d is not None and hasattr(d, "fmt_time"):
        return str(d.fmt_time(dt))
    t = to_ist(dt)
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def fmt_day(dt: datetime, now: datetime | None = None) -> str:
    d = _dates()
    if d is not None and hasattr(d, "fmt_day"):
        return str(d.fmt_day(dt, now=now))
    delta = (to_ist(dt).date() - ist_today(now)).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    if 0 < delta <= 6:
        return to_ist(dt).strftime("%a")
    return f"{to_ist(dt).day} {to_ist(dt).strftime('%b')}"


def fmt_due(dt: datetime, now: datetime | None = None) -> str:
    d = _dates()
    if d is not None and hasattr(d, "fmt_due"):
        return str(d.fmt_due(dt, now=now))
    return f"{fmt_day(dt, now)} · {fmt_time(dt)}"


def fmt_date(dt: datetime) -> str:
    d = _dates()
    if d is not None and hasattr(d, "fmt_date"):
        return str(d.fmt_date(dt))
    t = to_ist(dt)
    return f"{t.day} {t.strftime('%b')} {t.year}"


def fmt_datetime(dt: datetime) -> str:
    d = _dates()
    if d is not None and hasattr(d, "fmt_datetime"):
        return str(d.fmt_datetime(dt))
    return f"{fmt_date(dt)}, {fmt_time(dt)}"


@dataclass
class When:
    start: datetime  # UTC
    end: datetime | None
    has_time: bool


_WEEKDAYS = {n: i for i, n in enumerate(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])}
_WEEKDAY_WORDS = {
    "mon", "monday", "tue", "tues", "tuesday", "wed", "wednesday", "thu", "thur", "thurs", "thursday",
    "fri", "friday", "sat", "saturday", "sun", "sunday",
}
_TIME = re.compile(r"^(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$")
_IN = re.compile(r"^in\s+(\d+)\s*(minutes?|mins?|hours?|hrs?)$")


def _fallback_parse_when(text: str, now: datetime) -> When | None:
    """Tiny IST parser used only while api/dates.py is missing: [today|tomorrow|<weekday>] [<time>]."""
    s = re.sub(r"\s+", " ", text.strip().lower().rstrip(".!"))
    s = re.sub(r"^(on|by|at)\s+", "", s)
    m = _IN.match(s)
    if m:
        n = int(m.group(1))
        delta = timedelta(hours=n) if m.group(2).startswith("h") else timedelta(minutes=n)
        return When(now + delta, None, True)
    today = ist_today(now)
    day: date | None = None
    rest = s
    first, _, tail = s.partition(" ")
    if first == "today" or first == "tonight":
        day, rest = today, tail
    elif first in ("tomorrow", "tmrw", "tmr"):
        day, rest = today + timedelta(days=1), tail
    elif first in _WEEKDAY_WORDS:
        ahead = (_WEEKDAYS[first[:3]] - today.weekday()) % 7
        day, rest = today + timedelta(days=ahead), tail
    rest = re.sub(r"^(at|by)\s+", "", rest.strip())
    if not rest:
        if day is None:
            return None
        return When(ist_at(day, 0), None, False)
    tm = _TIME.match(rest)
    if not tm or (tm.group(3) is None and tm.group(2) is None and day is None):
        return None
    hour, minute = int(tm.group(1)), int(tm.group(2) or 0)
    if tm.group(3) == "pm" and hour < 12:
        hour += 12
    if tm.group(3) == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    start = ist_at(day or today, hour, minute)
    if day is None and start <= now:
        start += timedelta(days=1)  # prefer the future
    elif day == today and first in _WEEKDAY_WORDS and start <= now:
        start += timedelta(days=7)
    return When(start, None, True)


def parse_when(text: str, now: datetime | None = None) -> When | None:
    now = now or now_utc()
    d = _dates()
    if d is not None and hasattr(d, "parse_when"):
        w = d.parse_when(text, now=now)
        return None if w is None else When(w.start, w.end, bool(w.has_time))
    return _fallback_parse_when(text, now)
