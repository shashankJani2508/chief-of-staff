"""Dates and times: store UTC, show IST, and parse what Shashank types in code, never in the LLM.

IST is UTC+05:30 with no daylight saving, so every conversion is a fixed offset via zoneinfo.
`parse_when` turns short phrases ("tomorrow 9am", "Fri 5pm", "Sat 10 to 12", "in 2 hours",
"block 2 hours tomorrow") into UTC datetimes with IST meaning, preferring future dates. Small
regexes cover the phrases the app actually sees; dateparser (1.4.3, settings checked in
dateparser_data/settings.py) is the fallback for anything else that is a date on its own.

Assumption (no am/pm given): hours 1-7 mean afternoon/evening (2 -> 2 PM), 8-12 mean morning/noon.
Lecture and study blocks rarely start at 2 AM, so this is the least surprising reading.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

_MON_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


# ---------- conversions ----------


def now_utc() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    """Naive datetimes are treated as UTC (the storage convention)."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def to_ist(dt: datetime) -> datetime:
    return _as_utc(dt).astimezone(IST)


def ist_today(now: datetime | None = None) -> date:
    return to_ist(now or now_utc()).date()


def _ist_midnight_utc(day: date) -> datetime:
    return datetime.combine(day, time(0), tzinfo=IST).astimezone(UTC)


def ist_day_bounds(day: date) -> tuple[datetime, datetime]:
    """[start, end) of an IST calendar day, in UTC."""
    return _ist_midnight_utc(day), _ist_midnight_utc(day + timedelta(days=1))


def ist_week_bounds(day: date) -> tuple[datetime, datetime]:
    """[Monday 00:00 IST, next Monday 00:00 IST) of the week containing `day`, in UTC."""
    monday = day - timedelta(days=day.weekday())
    return _ist_midnight_utc(monday), _ist_midnight_utc(monday + timedelta(days=7))


# ---------- formatting (always IST, locale-independent) ----------


def fmt_time(dt: datetime) -> str:
    t = to_ist(dt)
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def _short_date(d: date) -> str:
    return f"{d.day} {_MON_NAMES[d.month - 1]}"


def fmt_day(dt: datetime, now: datetime | None = None) -> str:
    """"Today" / "Tomorrow" / "Yesterday" / weekday within the next 6 days / "12 Oct"."""
    d = to_ist(dt).date()
    delta = (d - ist_today(now)).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    if 2 <= delta <= 6:  # future only: a past "Wed" would read like next Wednesday
        return _DAY_NAMES[d.weekday()]
    return _short_date(d)


def fmt_due(dt: datetime, now: datetime | None = None) -> str:
    return f"{fmt_day(dt, now)} · {fmt_time(dt)}"


def fmt_date(dt: datetime) -> str:
    d = to_ist(dt).date()
    return f"{_short_date(d)} {d.year}"


def fmt_datetime(dt: datetime) -> str:
    return f"{fmt_date(dt)}, {fmt_time(dt)}"


# ---------- parsing ----------


@dataclass
class When:
    start: datetime  # UTC. Without a time: 00:00 IST of that day, in UTC
    end: datetime | None  # UTC; set for ranges, or start + duration when a time was given
    has_time: bool
    duration: timedelta | None = None  # "block 2 hours tomorrow": length known, start time not


_WD = {
    "monday": 0, "mon": 0, "tuesday": 1, "tues": 1, "tue": 1, "wednesday": 2, "weds": 2, "wed": 2,
    "thursday": 3, "thurs": 3, "thur": 3, "thu": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}
_WD_ALT = "|".join(sorted(_WD, key=len, reverse=True))
_MON_ALT = "jan|feb|mar|apr|may|jun|jul|aug|sept|sep|oct|nov|dec"
_AP = r"(?:a\.?m\.?|p\.?m\.?)"
_NUM = r"(?:\d+(?:\.\d+)?|an?|one|two|three|four|half an?)"
_UNIT = r"(?:hours?|hrs?|minutes?|mins?|days?|weeks?)"

_RE_IN = re.compile(rf"\bin\s+(?P<n>{_NUM})\s*(?P<u>{_UNIT})\b")
_RE_DATE_DM = re.compile(
    rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<mon>{_MON_ALT})[a-z]*\.?(?:,?\s+(?P<y>\d{{4}}))?\b"
)
_RE_DATE_MD = re.compile(
    rf"\b(?P<mon>{_MON_ALT})[a-z]*\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{{4}}))?\b"
)
_RE_DATE_NUM = re.compile(r"\b(?P<d>\d{1,2})/(?P<mo>\d{1,2})(?:/(?P<y>\d{2,4}))?\b")  # Indian DD/MM
_RE_DAYWORD = re.compile(r"\b(?P<w>day after tomorrow|today|tonight|tomorrow|tmrw|tmr|yesterday)\b")
_RE_WEEKDAY = re.compile(rf"\b(?:(?P<mod>next|this|coming)\s+)?(?P<wd>{_WD_ALT})\b")
_RE_RANGE = re.compile(
    rf"\b(?:from\s+)?(?P<h1>\d{{1,2}})(?::(?P<m1>[0-5]\d))?\s*(?P<a1>{_AP})?\s*(?:-|–|—|to|till|until)\s*"
    rf"(?P<h2>\d{{1,2}})(?::(?P<m2>[0-5]\d))?\s*(?P<a2>{_AP})?(?![\w:/])(?!\s*{_UNIT})"
)
_RE_TIME = re.compile(
    rf"(?:\b(?:at\s+|@\s*)?(?P<h>\d{{1,2}})(?::(?P<m>[0-5]\d))?\s*(?P<a>{_AP})(?![a-z]))"
    rf"|(?:(?:\bat\s+|@\s*)(?P<h2>\d{{1,2}})(?::(?P<m2>[0-5]\d))?\b)"
    rf"|(?:\b(?P<h3>\d{{1,2}}):(?P<m3>[0-5]\d)\b)"
    rf"|(?:\b(?:at\s+)?(?P<w>noon|midday|midnight)\b)"
)
_RE_DURATION = re.compile(rf"\b(?:for\s+)?(?P<n>{_NUM})\s*(?P<u>hours?|hrs?|hr|minutes?|mins?|min)\b")


def _num(raw: str) -> float:
    raw = raw.strip()
    words = {"a": 1.0, "an": 1.0, "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0}
    if raw.startswith("half"):
        return 0.5
    return words[raw] if raw in words else float(raw)


def _unit_delta(n: float, unit: str) -> timedelta:
    if unit.startswith("h"):
        return timedelta(hours=n)
    if unit.startswith("m"):
        return timedelta(minutes=n)
    if unit.startswith("d"):
        return timedelta(days=n)
    return timedelta(weeks=n)


def _hour24(h: int, ap: str | None) -> int | None:
    if ap:
        if not 1 <= h <= 12:
            return None
        pm = ap.startswith("p")
        return (h % 12) + (12 if pm else 0)
    if h > 23:
        return None
    if 1 <= h <= 7:
        return h + 12  # see module docstring
    return h


def _blank(s: str, m: re.Match[str]) -> str:
    """Blank a consumed match (keeps indices stable so later regexes can't reuse its digits)."""
    return s[: m.start()] + " " * (m.end() - m.start()) + s[m.end() :]


@dataclass
class _Parts:
    day: date | None = None
    weekday: int | None = None
    weekday_next: bool = False
    start_t: time | None = None
    end_t: time | None = None
    duration: timedelta | None = None
    offset: timedelta | None = None
    spans: list[tuple[int, int]] = field(default_factory=list)  # consumed (start, end) in the text


def _scan(text: str, today: date) -> _Parts:
    s = text.lower()
    p = _Parts()

    def took(m: re.Match[str]) -> None:
        nonlocal s
        p.spans.append((m.start(), m.end()))
        s = _blank(s, m)

    if m := _RE_IN.search(s):
        delta = _unit_delta(_num(m["n"]), m["u"])
        if m["u"].startswith(("d", "w")):
            p.day = today + timedelta(days=delta.days)
        else:
            p.offset = delta
        took(m)

    for rx in (_RE_DATE_DM, _RE_DATE_MD):
        if p.day is None and (m := rx.search(s)):
            month = [n.lower() for n in _MON_NAMES].index(m["mon"][:3]) + 1
            p.day = _make_date(int(m["d"]), month, m["y"], today)
            if p.day:
                took(m)
    if p.day is None and (m := _RE_DATE_NUM.search(s)):
        p.day = _make_date(int(m["d"]), int(m["mo"]), m["y"], today)
        if p.day:
            took(m)

    if p.day is None and (m := _RE_DAYWORD.search(s)):
        w = m["w"]
        offsets = {"today": 0, "tonight": 0, "yesterday": -1, "day after tomorrow": 2}
        p.day = today + timedelta(days=offsets.get(w, 1))
        took(m)
    if p.day is None and (m := _RE_WEEKDAY.search(s)):
        p.weekday = _WD[m["wd"]]
        p.weekday_next = m["mod"] == "next"
        took(m)

    if p.offset is None and (m := _RE_RANGE.search(s)):
        rng = _range_times(m)
        if rng:
            p.start_t, p.end_t = rng
            took(m)
    if p.offset is None and p.start_t is None and (m := _RE_TIME.search(s)):
        t = _single_time(m)
        if t:
            p.start_t = t
            took(m)

    if m := _RE_DURATION.search(s):
        p.duration = _unit_delta(_num(m["n"]), m["u"])
        took(m)
    return p


def _make_date(d: int, month: int, year: str | None, today: date) -> date | None:
    try:
        if year:
            y = int(year)
            return date(y + 2000 if y < 100 else y, month, d)
        cand = date(today.year, month, d)
        return cand if cand >= today else date(today.year + 1, month, d)  # prefer future
    except ValueError:
        return None


def _range_times(m: re.Match[str]) -> tuple[time, time] | None:
    h1, h2 = int(m["h1"]), int(m["h2"])
    m1, m2 = int(m["m1"] or 0), int(m["m2"] or 0)
    a1, a2 = m["a1"], m["a2"]
    end_h = _hour24(h2, a2)
    if end_h is None:
        return None
    if a1:
        start_h = _hour24(h1, a1)
    elif a2:  # "2 to 4pm" -> 2 PM; "10 to 12pm" -> 10 AM: the latest reading that starts before the end
        options = [x for x in (_hour24(h1, "am"), _hour24(h1, "pm")) if x is not None and x < end_h]
        start_h = max(options) if options else _hour24(h1, None)
    else:
        start_h = _hour24(h1, None)
        if start_h is not None and end_h <= start_h and end_h + 12 <= 23:
            end_h += 12  # "6 to 8" -> 6 PM to 8 PM
    if start_h is None:
        return None
    return time(start_h, m1), time(end_h, m2)


def _single_time(m: re.Match[str]) -> time | None:
    if m["w"]:
        return time(12, 0) if m["w"] in ("noon", "midday") else time(23, 59)  # "by midnight"
    h_raw = m["h"] or m["h2"] or m["h3"]
    mins = int(m["m"] or m["m2"] or m["m3"] or 0)
    ap = m["a"] if m["h"] else None
    hour = _hour24(int(h_raw), ap) if not m["h3"] else (int(h_raw) if int(h_raw) <= 23 else None)
    if m["h3"] and hour is not None and 1 <= hour <= 7:
        hour += 12  # bare "5:30" follows the same afternoon rule
    return time(hour, mins) if hour is not None else None


def _dateparser_fallback(text: str, now: datetime) -> When | None:
    from dateparser.date import DateDataParser

    base = to_ist(now).replace(tzinfo=None)
    ddp = DateDataParser(languages=["en"], settings={
        "TIMEZONE": "Asia/Kolkata", "RETURN_AS_TIMEZONE_AWARE": True, "PREFER_DATES_FROM": "future",
        "RELATIVE_BASE": base, "RETURN_TIME_AS_PERIOD": True, "DATE_ORDER": "DMY",
    })
    data = ddp.get_date_data(text.strip())
    if data is None or data.date_obj is None:
        return None
    dt = data.date_obj
    if data.period == "time":
        return When(start=_as_utc(dt).replace(second=0, microsecond=0), end=None, has_time=True)
    return When(start=_ist_midnight_utc(to_ist(dt).date()), end=None, has_time=False)


def parse_when(text: str, now: datetime | None = None) -> When | None:
    """Parse a short date/time phrase with IST meaning. Returns None when there is no date or time."""
    if not text or not text.strip():
        return None
    now = _as_utc(now or now_utc())
    now_ist = to_ist(now)
    today = now_ist.date()
    p = _scan(text, today)

    if p.offset is not None:
        start = (now + p.offset).replace(second=0, microsecond=0)
        return When(start=start, end=start + p.duration if p.duration else None, has_time=True,
                    duration=p.duration)

    has_time = p.start_t is not None
    if p.day is None and p.weekday is None and not has_time:
        if p.duration is not None:  # "block 2 hours": no day given -> today, start time open
            return When(start=_ist_midnight_utc(today), end=None, has_time=False, duration=p.duration)
        return _dateparser_fallback(text, now)

    def at(day: date, t: time) -> datetime:
        return datetime.combine(day, t, tzinfo=IST)

    day = p.day
    if day is None and p.weekday is not None:
        delta = (p.weekday - today.weekday()) % 7
        if delta == 0 and (p.weekday_next or (has_time and p.start_t and at(today, p.start_t) <= now_ist)):
            delta = 7
        day = today + timedelta(days=delta)
    if day is None:  # time only: today, or tomorrow if that time has passed
        assert p.start_t is not None
        day = today if at(today, p.start_t) > now_ist else today + timedelta(days=1)

    if not has_time:
        return When(start=_ist_midnight_utc(day), end=None, has_time=False, duration=p.duration)
    assert p.start_t is not None
    start = at(day, p.start_t).astimezone(UTC)
    end: datetime | None = None
    if p.end_t is not None:
        end = at(day, p.end_t).astimezone(UTC)
        if end <= start:
            end += timedelta(days=1)
    elif p.duration is not None:
        end = start + p.duration
    duration = (end - start) if end is not None else None
    return When(start=start, end=end, has_time=True, duration=duration)


def when_span(text: str, now: datetime | None = None) -> str | None:
    """The substring of `text` that `parse_when` reads as a date/time (e.g. for slash commands)."""
    if not text:
        return None
    p = _scan(text, ist_today(now))
    if not p.spans or len(text.lower()) != len(text):
        return None
    lo, hi = min(a for a, _ in p.spans), max(b for _, b in p.spans)
    span = text[lo:hi].strip()
    return span or None
