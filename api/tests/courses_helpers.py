"""Builders shared by the Courses tests (rows are inserted directly; nothing here calls a live service)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from api.models import Document
from api.models.revise import Course, CourseSession

IST = ZoneInfo("Asia/Kolkata")


def ist(text: str) -> datetime:
    """'2026-10-28 10:00' (IST) -> aware UTC datetime."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=IST).astimezone(UTC)


def make_course(db: Session, name: str = "AI with Mihirr Sose", term: str = "Term 2", nexus_id: str = "c1",
                instructor: str | None = "Mihirr Sose", **kw: Any) -> Course:
    c = Course(term=term, name=name, aliases=[], source="nexus", nexus_id=nexus_id, instructor=instructor, **kw)
    db.add(c)
    db.flush()
    return c


def make_session(db: Session, course: Course, start: str, minutes: int = 90, *, cancelled: bool = False,
                 eid: str | None = None, **kw: Any) -> CourseSession:
    s0 = ist(start)
    s = CourseSession(course_id=course.id, nexus_event_id=eid or f"e-{course.id}-{start}", title=course.name,
                      starts_at=s0, ends_at=s0 + timedelta(minutes=minutes), cancelled=cancelled,
                      status="cancelled" if cancelled else "scheduled", **kw)
    db.add(s)
    db.flush()
    return s


def make_doc(db: Session, sid: str, title: str, course: Course, *, when: str | None = None,
             topic: str = "Resources", doc_type: str | None = "other", link: str | None = "https://x.test/d",
             source: str = "nexus") -> Document:
    d = Document(source_type=source, source_id=sid, title=title, course=course.name, term=course.term,
                 doc_type=doc_type, tags_locked=True, link=link, modified_at=ist(when) if when else None,
                 extra={"topic": topic})
    db.add(d)
    db.flush()
    return d
