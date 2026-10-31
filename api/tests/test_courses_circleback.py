"""Circleback webhook: signature, idempotency, matching (pure function) and indexing."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.courses.circleback import CourseCand, SessionCand, match_meeting
from api.models import Document
from api.tests.courses_helpers import ist, make_course, make_session

SECRET = "whsec-test"
URL = "/api/hooks/circleback"


def sign(raw: bytes, secret: str = SECRET) -> dict[str, str]:
    return {"X-Signature": hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest(),
            "Content-Type": "application/json"}


def meeting(mid: str = "123", name: str = "AI with Mihirr Sose", at: str = "2026-10-28T04:31:00Z") -> dict[str, Any]:
    return {"id": mid, "name": name, "createdAt": at, "duration": 5280, "url": f"https://circleback.ai/meetings/{mid}",
            "tags": ["lecture"], "icalUid": "u1", "attendees": [{"name": "Shashank", "email": "s@x.test"}],
            "notes": "## Summary\nRAG was covered.", "insights": {},
            "actionItems": [{"id": 1, "title": "Read paper", "description": "p1", "status": "PENDING",
                             "assignee": {"name": "Shashank", "email": "s@x.test"}}],
            "transcript": [{"speaker": "Mihirr", "text": "Welcome", "timestamp": 750.0}]}


@pytest.fixture
def secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "circleback_webhook_secret", SECRET)


def post(client: Any, body: dict[str, Any], secret: str = SECRET) -> Any:
    raw = json.dumps(body).encode()
    return client.post(URL, content=raw, headers=sign(raw, secret))


def test_secret_unset_is_503(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "circleback_webhook_secret", "")
    raw = b"{}"
    assert client.post(URL, content=raw, headers=sign(raw)).status_code == 503


def test_bad_or_missing_signature_is_401_and_stores_nothing(client: Any, db: Session, secret: None) -> None:
    assert post(client, meeting(), secret="wrong").status_code == 401
    assert client.post(URL, content=json.dumps(meeting()).encode()).status_code == 401
    assert db.scalars(select(Document)).all() == []


def test_oversized_is_413(client: Any, secret: None) -> None:
    raw = b"x" * 4_800_000
    assert client.post(URL, content=raw, headers=sign(raw)).status_code == 413


def test_matched_meeting_is_indexed_and_idempotent(client: Any, db: Session, secret: None) -> None:
    c = make_course(db)
    sess = make_session(db, c, "2026-10-28 10:00")
    db.commit()
    r = post(client, meeting())
    assert r.status_code == 200 and r.json() == {"ok": True, "matched": True}
    assert post(client, meeting()).json() == {"ok": True, "matched": True}  # retry: same meeting
    db.expire_all()
    doc = db.scalars(select(Document).where(Document.source_type == "circleback")).one()
    assert (doc.course, doc.term, doc.tags_locked, doc.doc_type) == (c.name, c.term, True, "meeting_notes")
    assert doc.extra and doc.extra["session_id"] == sess.id and doc.extra["circleback_id"] == "123"
    assert doc.extra["action_items"][0]["assignee"] == "Shashank"
    locs = [p.location for p in doc.passages]
    assert locs == ['Circleback "AI with Mihirr Sose" › Notes', 'Circleback "AI with Mihirr Sose" › Action items',
                    'Circleback "AI with Mihirr Sose" › Transcript 00:12:30']
    detail = service_summary(db, c.id)
    assert detail == doc.id


def service_summary(db: Session, course_id: int) -> int | None:
    from api.courses import service

    d = service.course_detail(db, course_id)
    assert d is not None
    return d.lectures[0].summary.document_id if d.lectures[0].summary else None


def test_unmatched_meeting_stays_unsorted_and_is_not_moved_on_retry(client: Any, db: Session, secret: None) -> None:
    c = make_course(db)
    make_session(db, c, "2026-10-28 10:00")
    db.commit()
    r = post(client, meeting("9", "Dinner with friends", "2026-10-25T14:00:00Z"))
    assert r.json() == {"ok": True, "matched": False}
    db.expire_all()
    doc = db.scalars(select(Document)).one()
    assert doc.course is None and doc.tags_locked and (doc.extra or {})["session_id"] is None


def test_redelivery_keeps_a_hand_attached_lecture(client: Any, db: Session, secret: None) -> None:
    c = make_course(db)
    s1 = make_session(db, c, "2026-10-28 10:00")
    s2 = make_session(db, c, "2026-11-02 10:00")
    db.commit()
    assert post(client, meeting()).json()["matched"] is True
    doc = db.scalars(select(Document)).one()
    doc.extra = {**(doc.extra or {}), "session_id": s2.id}
    db.commit()
    post(client, meeting())
    db.expire_all()
    assert db.scalars(select(Document)).one().extra["session_id"] == s2.id  # type: ignore[index]
    assert s1.id != s2.id


# ---- matching, pure ----


def cand(i: int, cid: int, start: str, mins: int = 90) -> SessionCand:
    s = ist(start)
    from datetime import timedelta

    return SessionCand(i, cid, s, s + timedelta(minutes=mins))


COURSES = {1: CourseCand(1, "AI with Mihirr Sose", "Mihirr Sose"),
           2: CourseCand(2, "Operations and Supply Chain Management with Prof. Brish", "Prof. Brish"),
           3: CourseCand(3, "First Principles Lab with Pranjal Bangani", "Pranjal Bangani"),
           4: CourseCand(4, "Business Frameworks with Pranjal Bangani", "Pranjal Bangani")}


def test_match_by_overlap_and_tie_break() -> None:
    sessions = [cand(10, 1, "2026-11-03 09:30"), cand(11, 2, "2026-11-03 11:30")]
    assert match_meeting("zzz", ist("2026-11-03 09:35"), sessions, COURSES) == 10  # one course overlaps
    assert match_meeting("zzz", ist("2026-11-03 09:05"), sessions, COURSES) == 10  # 30 min early still counts
    # 11:15 is inside both courses' +-30 min windows -> the name decides
    assert match_meeting("AI with Mihirr", ist("2026-11-03 11:15"), sessions, COURSES) == 10
    assert match_meeting("Operations and Supply Chain", ist("2026-11-03 11:15"), sessions, COURSES) == 11
    assert match_meeting("Weekly chat", ist("2026-11-03 11:15"), sessions, COURSES) is None  # no clear winner


def test_same_day_fallback_and_unsorted() -> None:
    sessions = [cand(10, 1, "2026-11-03 09:30"), cand(12, 3, "2026-11-03 14:00"), cand(13, 4, "2026-11-03 16:00")]
    assert match_meeting("AI with Mihirr Sose", ist("2026-11-03 19:00"), sessions, COURSES) == 10
    assert match_meeting("AI with Mihirr Sose", ist("2026-11-04 19:00"), sessions, COURSES) is None  # other day
    assert match_meeting("Pranjal", ist("2026-11-03 19:00"), sessions, COURSES) is None  # two courses, no winner
    assert match_meeting("class", ist("2026-11-03 19:00"), sessions, COURSES) is None  # too generic
    cancelled_out = [s for s in sessions if s.course_id != 1]
    assert match_meeting("AI with Mihirr Sose", ist("2026-11-03 19:00"), cancelled_out, COURSES) is None
