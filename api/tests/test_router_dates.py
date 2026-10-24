"""api/dates.py: IST parsing and formatting, with a fixed 'now' across the UTC/IST date boundary.

now = 2026-10-23T20:00Z = Saturday 24 Oct 2026, 01:30 IST (UTC still says Friday).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from api.dates import (
    IST,
    fmt_date,
    fmt_datetime,
    fmt_day,
    fmt_due,
    fmt_time,
    ist_day_bounds,
    ist_today,
    ist_week_bounds,
    parse_when,
    to_ist,
    when_span,
)

NOW = datetime(2026, 10, 23, 20, 0, tzinfo=UTC)


def ist(y: int, mo: int, d: int, h: int = 0, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=IST).astimezone(UTC)


def test_ist_midnight_boundary() -> None:
    assert ist_today(NOW) == date(2026, 10, 24)
    start, end = ist_day_bounds(date(2026, 10, 24))
    assert start == datetime(2026, 10, 23, 18, 30, tzinfo=UTC)
    assert end - start == timedelta(days=1)
    mon, next_mon = ist_week_bounds(date(2026, 10, 24))
    assert to_ist(mon).date() == date(2026, 10, 19) and to_ist(next_mon).date() == date(2026, 10, 26)
    assert to_ist(datetime(2026, 10, 23, 20, 0)).hour == 1  # naive = UTC


def test_tomorrow_9am() -> None:
    w = parse_when("tomorrow 9am", NOW)
    assert w and w.has_time and w.start == ist(2026, 10, 25, 9) and w.end is None


def test_friday_5pm_prefers_future() -> None:
    w = parse_when("Fri 5pm", NOW)  # Friday 23 Oct is already past in IST
    assert w and w.start == ist(2026, 10, 30, 17)


def test_sat_range_today_in_ist() -> None:
    w = parse_when("Sat 10 to 12", NOW)  # it is Saturday 01:30 IST, so this Saturday
    assert w and w.has_time and w.start == ist(2026, 10, 24, 10) and w.end == ist(2026, 10, 24, 12)


def test_range_forms() -> None:
    w = parse_when("from 2 to 4pm", NOW)
    assert w and w.start == ist(2026, 10, 24, 14) and w.end == ist(2026, 10, 24, 16)
    w = parse_when("Sun 10am-12pm", NOW)
    assert w and w.start == ist(2026, 10, 25, 10) and w.end == ist(2026, 10, 25, 12)


def test_tomorrow_without_time() -> None:
    w = parse_when("tomorrow", NOW)
    assert w and not w.has_time and w.start == ist(2026, 10, 25) and w.end is None


def test_in_two_hours() -> None:
    w = parse_when("in 2 hours", NOW)
    assert w and w.has_time and w.start == NOW + timedelta(hours=2)


def test_duration_without_start_time() -> None:
    w = parse_when("block 2 hours tomorrow", NOW)
    assert w and not w.has_time and w.start == ist(2026, 10, 25) and w.duration == timedelta(hours=2)


def test_nothing_to_parse() -> None:
    assert parse_when("hmm", NOW) is None
    assert parse_when("", NOW) is None


def test_when_span_is_verbatim() -> None:
    assert when_span("remind me to submit FSA tomorrow 9am", NOW) == "tomorrow 9am"
    assert when_span("block Sat 10 to 12 for revision", NOW) == "Sat 10 to 12"
    assert when_span("my CV", NOW) is None


def test_formatting() -> None:
    assert fmt_time(ist(2026, 10, 24, 17)) == "5:00 PM"
    assert fmt_time(ist(2026, 10, 24, 0, 5)) == "12:05 AM"
    assert fmt_due(ist(2026, 10, 24, 17), NOW) == "Today · 5:00 PM"
    assert fmt_due(ist(2026, 10, 25, 9), NOW) == "Tomorrow · 9:00 AM"
    assert fmt_due(ist(2026, 10, 30, 17), NOW) == "Fri · 5:00 PM"
    assert fmt_due(ist(2026, 11, 12, 17), NOW) == "12 Nov · 5:00 PM"
    assert fmt_day(ist(2026, 10, 23, 12), NOW) == "Yesterday"
    assert fmt_day(ist(2026, 10, 20, 12), NOW) == "20 Oct"  # past dates never show a weekday
    assert fmt_date(ist(2026, 10, 12)) == "12 Oct 2026"
    assert fmt_datetime(ist(2026, 10, 12, 21, 14)) == "12 Oct 2026, 9:14 PM"
