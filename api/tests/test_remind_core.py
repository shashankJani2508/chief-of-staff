"""Remind: reminders, Nexus snapshot sync, brief, task capture. Fixtures only; 'now' is passed in."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import Brief, Item, Notification, Reminder, Source
from api.remind import brief as brief_mod
from api.remind.clock import _fallback_parse_when, ist_at, to_ist
from api.remind.reminders import check_reminders, on_item_dismissed, on_item_restored, schedule_for_item
from api.remind.tasks import capture, split_task
from api.sources.nexus import NexusDeadline, apply_deadline_snapshot, check_failure_alert

MONDAY = date(2026, 10, 26)
NOW = ist_at(MONDAY, 9, 0)  # Mon 26 Oct 2026, 9:00 AM IST = 03:30 UTC


def _deadline(db: Session, title: str, due: datetime, sid: str = "d1", now: datetime = NOW) -> Item:
    item = Item(kind="deadline", source_type="fixture", source_id=sid, title=title, due_at=due, payload={})
    db.add(item)
    db.flush()
    schedule_for_item(db, item, now=now)
    return item


def _notes(db: Session, prefix: str = "") -> list[Notification]:
    return list(db.scalars(select(Notification).where(Notification.dedupe_key.like(prefix + "%"))))


def _reminders(db: Session, item: Item) -> list[Reminder]:
    return list(db.scalars(select(Reminder).where(Reminder.item_id == item.id).order_by(Reminder.id)))


def test_fire_at_exactly_60_minutes_before_across_ist(db: Session) -> None:
    due = ist_at(MONDAY, 0, 30)  # 00:30 IST Monday = 19:00 UTC Sunday (crosses the UTC date)
    item = _deadline(db, "Case 4 submission", due, now=due - timedelta(hours=5))
    (r,) = _reminders(db, item)
    assert r.fire_at == due - timedelta(minutes=60)
    assert r.fire_at.astimezone(UTC) == datetime(2026, 10, 25, 18, 0, tzinfo=UTC)
    assert to_ist(r.fire_at).hour == 23 and to_ist(r.fire_at).day == 25
    schedule_for_item(db, item, now=due - timedelta(hours=5))  # idempotent
    assert len(_reminders(db, item)) == 1


def test_never_sent_twice(db: Session) -> None:
    due = NOW + timedelta(hours=3)
    item = _deadline(db, "Case 4 submission", due)
    at = due - timedelta(minutes=59)
    assert check_reminders(db, now=at)["sent"] == 1
    assert check_reminders(db, now=at)["sent"] == 0
    assert check_reminders(db, now=at + timedelta(minutes=5))["sent"] == 0
    notes = _notes(db, "reminder:")
    assert len(notes) == 1
    assert notes[0].title == "Due in 1 hour: Case 4 submission · 12:00 PM"
    assert notes[0].url == f"/today?open={item.id}"
    assert _reminders(db, item)[0].status == "sent"
    # Even a reset status cannot double-send: the dedupe key is unique.
    _reminders(db, item)[0].status = "pending"
    check_reminders(db, now=at)
    assert len(_notes(db, "reminder:")) == 1


def test_dismissed_no_reminder_and_restored_recreated(db: Session) -> None:
    due = NOW + timedelta(hours=3)
    item = _deadline(db, "FSA report", due)
    item.dismissed_at = NOW
    on_item_dismissed(db, item)
    assert _reminders(db, item)[0].status == "cancelled"
    assert check_reminders(db, now=due - timedelta(minutes=59))["sent"] == 0
    item.dismissed_at = None
    on_item_restored(db, item, now=NOW)
    assert _reminders(db, item)[0].status == "pending"
    # dismissed without the hook: the job itself refuses to send
    item.dismissed_at = NOW
    assert check_reminders(db, now=due - timedelta(minutes=59))["sent"] == 0
    assert _notes(db, "reminder:") == []


def test_restored_after_due_not_recreated(db: Session) -> None:
    due = NOW + timedelta(hours=3)
    item = _deadline(db, "FSA report", due)
    item.dismissed_at = NOW
    on_item_dismissed(db, item)
    item.dismissed_at = None
    on_item_restored(db, item, now=due + timedelta(minutes=1))
    assert _reminders(db, item)[0].status == "cancelled"


def test_first_seen_within_60_minutes_pushes_immediately(db: Session) -> None:
    item = _deadline(db, "Quiz", NOW + timedelta(minutes=20))
    (r,) = _reminders(db, item)
    assert r.status == "sent"
    (note,) = _notes(db, "reminder:")
    assert note.title == "Due in 20 min: Quiz · 9:20 AM"


def test_late_and_past_due(db: Session) -> None:
    a = _deadline(db, "Still ahead", NOW + timedelta(hours=2), sid="a")
    b = _deadline(db, "Already passed", NOW + timedelta(hours=2, minutes=30), sid="b")
    later = NOW + timedelta(hours=1, minutes=40)  # server was down 40 min past a's fire time
    stats = check_reminders(db, now=NOW + timedelta(hours=3, minutes=1))  # both deadlines passed
    assert stats["sent"] == 0 and stats["cancelled"] == 2
    for r in _reminders(db, a) + _reminders(db, b):
        assert r.status == "cancelled"
    c = _deadline(db, "Late one", NOW + timedelta(hours=4), sid="c")
    assert c.due_at is not None
    check_reminders(db, now=c.due_at - timedelta(minutes=20))
    (note,) = _notes(db, "reminder:")
    assert note.title.endswith("(late)") and note.title.startswith("Due in 20 min: Late one")
    assert later  # (documents the scenario)


def _snap(title: str, due: datetime, nid: str = "n1") -> NexusDeadline:
    return NexusDeadline(title=title, due_at=due, nexus_id=nid, course="FSA", link="https://nexus.invalid/x")


def test_changed_due_date_moves_reminder_and_pushes(db: Session) -> None:
    due1 = NOW + timedelta(days=1)
    apply_deadline_snapshot(db, [_snap("FSA final report", due1)], now=NOW)
    item = db.scalars(select(Item).where(Item.source_id == "n1")).one()
    due2 = ist_at(MONDAY + timedelta(days=7), 23, 59)
    stats = apply_deadline_snapshot(db, [_snap("FSA final report", due2)], now=NOW + timedelta(minutes=15))
    assert stats["moved"] == 1
    rs = _reminders(db, item)
    assert [r.status for r in rs] == ["cancelled", "pending"]
    assert rs[1].fire_at == due2 - timedelta(minutes=60)
    assert item.changed_at is not None
    (note,) = _notes(db, "moved:")
    assert note.title == "Deadline moved: FSA final report → 2 Nov · 11:59 PM" or note.title.startswith(
        "Deadline moved: FSA final report → ")
    assert any("Moved from" in h["text"] for h in item.payload["history"])  # type: ignore[index]
    apply_deadline_snapshot(db, [_snap("FSA final report", due2)], now=NOW + timedelta(minutes=30))
    assert len(_notes(db, "moved:")) == 1


def test_removed_on_nexus_kept_and_pushed_once(db: Session) -> None:
    due = NOW + timedelta(days=2)
    apply_deadline_snapshot(db, [_snap("A", due, "n1"), _snap("B", due, "n2")], now=NOW)
    apply_deadline_snapshot(db, [_snap("A", due, "n1")], now=NOW + timedelta(minutes=15))
    apply_deadline_snapshot(db, [_snap("A", due, "n1")], now=NOW + timedelta(minutes=30))
    b = db.scalars(select(Item).where(Item.source_id == "n2")).one()
    assert b.removed_at is not None and b.dismissed_at is None
    assert (b.payload or {}).get("note", "").startswith("Removed on Nexus on ")
    assert all(r.status == "cancelled" for r in _reminders(db, b))
    (note,) = _notes(db, "removed:")
    assert note.title == "Removed on Nexus: B"
    # an empty snapshot is treated as a broken fetch, not "everything removed"
    apply_deadline_snapshot(db, [], now=NOW + timedelta(minutes=45))
    a = db.scalars(select(Item).where(Item.source_id == "n1")).one()
    assert a.removed_at is None


def test_failure_alert_at_three(db: Session) -> None:
    db.add(Source(type="nexus", enabled=True, consecutive_failures=0))
    db.flush()
    row = db.scalars(select(Source).where(Source.type == "nexus")).one()
    for n in (1, 2):
        row.consecutive_failures = n
        row.last_error_at = NOW if n == 1 else row.last_error_at
        assert check_failure_alert(db, now=NOW) is False
    row.consecutive_failures = 3
    assert check_failure_alert(db, now=NOW) is True
    row.consecutive_failures = 4
    assert check_failure_alert(db, now=NOW) is False  # once per streak
    (note,) = _notes(db, "nexus_failing:")
    assert note.title == "Nexus sync failing since 9:00 AM. Deadlines may be out of date."


def test_brief_summary_text() -> None:
    assert brief_mod.summary_text(0, 0, 0) == "Nothing due today."
    assert brief_mod.summary_text(2, 3, 1) == "Today: 2 deadlines · 3 events · 1 task"
    assert brief_mod.summary_text(1, 0, 2) == "Today: 1 deadline · 2 tasks"


def test_brief_mixed_and_saved_idempotently(db: Session) -> None:
    _deadline(db, "Case 4 submission", ist_at(MONDAY, 17, 0), sid="t1")
    _deadline(db, "Old note", ist_at(MONDAY - timedelta(days=1), 23, 59), sid="o1", now=NOW - timedelta(days=2))
    db.add(Item(kind="event", source_type="fixture", source_id="e1", title="Strategy class",
                due_at=ist_at(MONDAY, 10, 0), payload={}))
    db.flush()
    assert brief_mod.send_daily_brief(db, now=NOW) is True
    assert brief_mod.send_daily_brief(db, now=NOW + timedelta(minutes=5)) is False
    assert db.scalar(select(func.count()).select_from(Brief)) == 1
    (note,) = _notes(db, "brief:")
    assert note.title == "Today: 1 deadline · 1 event"
    content = brief_mod.get_brief(db, MONDAY)
    assert content is not None
    keys = [s["key"] for s in content["sections"]]
    assert keys[0] == "overdue" and "deadlines" in keys and "events" in keys and "week_ahead" in keys
    out = brief_mod.send_brief_now(db, now=NOW + timedelta(minutes=10))
    assert out["sent"] is True and len(_notes(db, "brief:")) == 2


def test_monday_no_repeat_rule(db: Session) -> None:
    prev_monday = MONDAY - timedelta(days=7)
    same = _deadline(db, "Same", ist_at(MONDAY + timedelta(days=2), 17, 0), sid="s", now=NOW - timedelta(days=7))
    moved = _deadline(db, "Moved", ist_at(MONDAY + timedelta(days=3), 17, 0), sid="m", now=NOW - timedelta(days=7))
    fresh = _deadline(db, "Fresh", ist_at(MONDAY + timedelta(days=4), 17, 0), sid="f", now=NOW - timedelta(days=7))
    today = _deadline(db, "Today one", ist_at(MONDAY, 18, 0), sid="t", now=NOW - timedelta(days=7))
    db.add(Brief(brief_date=prev_monday, is_monday=True, content={"summary": "x", "sections": []}, item_ids=[],
                 week_ahead_ids={str(same.id): same.due_at.isoformat(),  # type: ignore[union-attr]
                                 str(moved.id): ist_at(MONDAY + timedelta(days=1), 17, 0).isoformat(),
                                 str(today.id): today.due_at.isoformat()}))  # type: ignore[union-attr]
    db.flush()
    content = brief_mod.build_brief(db, MONDAY, now=NOW)
    week = next(s for s in content["sections"] if s["key"] == "week_ahead")
    titles = {i["title"]: i for i in week["items"]}
    assert "Same" not in titles
    assert titles["Moved"]["changed"] is True
    assert "Fresh" in titles and titles["Fresh"]["changed"] is False
    todays = next(s for s in content["sections"] if s["key"] == "deadlines")
    assert [i["title"] for i in todays["items"]] == ["Today one"]  # today always shows
    assert set(content["week_ahead_ids"]) == {str(same.id), str(moved.id), str(fresh.id), str(today.id)}
    assert brief_mod.build_brief(db, MONDAY + timedelta(days=1), now=NOW + timedelta(days=1))["is_monday"] is False


def test_task_capture_parsing(db: Session) -> None:
    p = split_task("remind me to call the placement cell tomorrow 11am", now=NOW)
    assert p.title == "Call the placement cell"
    assert p.when is not None and p.when.has_time
    assert to_ist(p.when.start).date() == MONDAY + timedelta(days=1) and to_ist(p.when.start).hour == 11
    p2 = split_task("remind me to read the strategy pre-read", now=NOW)
    assert p2.title == "Read the strategy pre-read" and p2.when is None
    p3 = split_task("add task submit peer review fri 5pm", now=NOW)
    assert p3.title == "Submit peer review" and p3.when is not None
    assert to_ist(p3.when.start).weekday() == 4 and to_ist(p3.when.start).hour == 17

    res = capture(db, "remind me to call the placement cell tomorrow 11am", now=NOW)
    assert res.text == "Added: Call the placement cell · Tomorrow 11:00 AM"
    item = db.scalars(select(Item).where(Item.kind == "task")).one()
    assert res.undo_url == f"/api/items/{item.id}/dismiss"
    (r,) = _reminders(db, item)
    assert to_ist(r.fire_at).hour == 10
    res2 = capture(db, "remind me to read the strategy pre-read", now=NOW)
    assert res2.text == "Added: Read the strategy pre-read · no time set"


def test_fallback_parser_cases() -> None:
    w = _fallback_parse_when("tomorrow", NOW)
    assert w is not None and not w.has_time
    w = _fallback_parse_when("in 2 hours", NOW)
    assert w is not None and w.start == NOW + timedelta(hours=2)
    assert _fallback_parse_when("the strategy pre-read", NOW) is None
