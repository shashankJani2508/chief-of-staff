"""Circleback meetings -> FIND index (source "circleback") and the matching lecture.

Circleback (https://circleback.ai/docs/webhook-integration) POSTs a finished meeting as JSON with the
header `X-Signature` = hex HMAC-SHA256 of the RAW body under the automation's signing secret. Retries up to
9 times, so everything here is idempotent on the meeting `id`.

Matching a meeting to a lecture is plain code, never the LLM (`match_meeting`, a pure function):
 1. the meeting start falls within [event.start - 30 min, event.end + 30 min] of a class event;
 2. several courses overlap -> a clear fuzzy winner of the meeting name vs course title + instructor;
 3. nothing overlaps -> the name matches exactly one course with high confidence AND an event of that
    course is on the same IST day;
 4. otherwise unsorted (still searchable in Find). Never guess.
Logs hold ids and counts only, never notes or transcript text.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Document
from api.models.revise import Course, CourseSession
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef

log = logging.getLogger("cos.circleback")

SOURCE = "circleback"
MAX_BODY_BYTES = 4_718_592  # 4.5 MB, Vercel's request body limit
OVERLAP_SLACK = timedelta(minutes=30)
TIE_MIN_SCORE = 70  # step 2: a winner needs at least this score ...
TIE_MARGIN = 10  # ... and to beat the runner-up by this many points
SAME_DAY_MIN_SCORE = 90  # step 3: "high confidence"
IST = ZoneInfo("Asia/Kolkata")
_SMALL = {"and", "of", "the", "for", "in", "to", "with", "a", "an", "class", "lecture", "meeting", "session"}


# ---- signature ----------------------------------------------------------------------------------


def signature_ok(raw: bytes, header: str | None, secret: str) -> bool:
    if not secret or not header:
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.strip().lower().removeprefix("sha256=").encode())


# ---- matching (pure) ----------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionCand:
    id: int
    course_id: int
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class CourseCand:
    id: int
    name: str
    instructor: str | None = None


def _significant(text: str) -> bool:
    return any(len(w) >= 4 and w not in _SMALL for w in re.findall(r"[a-z0-9]+", text.lower()))


def name_score(name: str, course: CourseCand) -> float:
    """0-100: how well a meeting name points at this course (title or instructor)."""
    if not _significant(name):
        return 0.0
    n = name.lower()
    scores = [fuzz.token_set_ratio(n, course.name.lower())]
    if course.instructor:
        scores.append(fuzz.token_set_ratio(n, course.instructor.lower()))
    return float(max(scores))


def _clear_winner(scored: list[tuple[float, int]], min_score: float) -> int | None:
    scored = sorted(scored, reverse=True)
    if not scored or scored[0][0] < min_score:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < TIE_MARGIN:
        return None
    return scored[0][1]


def _nearest(sessions: list[SessionCand], at: datetime) -> SessionCand:
    return min(sessions, key=lambda s: (abs((s.starts_at - at).total_seconds()), s.id))


def match_meeting(name: str, started_at: datetime, sessions: list[SessionCand],
                  courses: dict[int, CourseCand]) -> int | None:
    """The id of the matching class session, or None (unsorted)."""
    overlapping = [s for s in sessions if s.course_id in courses
                   and s.starts_at - OVERLAP_SLACK <= started_at <= s.ends_at + OVERLAP_SLACK]
    by_course: dict[int, list[SessionCand]] = {}
    for s in overlapping:
        by_course.setdefault(s.course_id, []).append(s)
    if len(by_course) == 1:
        return _nearest(next(iter(by_course.values())), started_at).id
    if len(by_course) > 1:
        win = _clear_winner([(name_score(name, courses[cid]), cid) for cid in by_course], TIE_MIN_SCORE)
        return _nearest(by_course[win], started_at).id if win is not None else None
    # nothing overlaps: the name must single out one course AND one of its events is on the same IST day
    day = started_at.astimezone(IST).date()
    win = _clear_winner([(name_score(name, c), c.id) for c in courses.values()], SAME_DAY_MIN_SCORE)
    if win is None:
        return None
    same_day = [s for s in sessions if s.course_id == win and s.starts_at.astimezone(IST).date() == day]
    return _nearest(same_day, started_at).id if same_day else None


# ---- payload -> document ------------------------------------------------------------------------


def _parse_dt(raw: Any) -> datetime:
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return datetime.now(UTC)


def _hms(raw: Any) -> str:
    if isinstance(raw, str) and ":" in raw:
        return raw
    try:
        s = int(float(raw))
    except (TypeError, ValueError):
        s = 0
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _person(raw: Any) -> dict[str, str | None]:
    raw = raw if isinstance(raw, dict) else {}
    return {"name": raw.get("name") or None, "email": raw.get("email") or None}


def normalise_action_items(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict) or not a.get("title"):
            continue
        assignee = a.get("assignee")
        out.append({"title": str(a["title"]), "description": a.get("description") or None,
                    "assignee": (assignee.get("name") if isinstance(assignee, dict) else assignee) or None,
                    "status": str(a.get("status") or "PENDING").upper()})
    return out


def build_passages(name: str, payload: dict[str, Any]) -> list[ParsedPassage]:
    from api.config import PASSAGE_MAX_TOKENS
    from api.parsing.extract import _chunk_text, _number

    units: list[tuple[str, str]] = []
    base = f'Circleback "{name}"'
    units += [(f"{base} › Notes", c) for c in _chunk_text(str(payload.get("notes") or ""))]
    lines = []
    for a in normalise_action_items(payload.get("actionItems")):
        who = f" ({a['assignee']})" if a["assignee"] else ""
        desc = f": {a['description']}" if a["description"] else ""
        lines.append(f"- {a['title']}{who} [{a['status']}]{desc}")
    units += [(f"{base} › Action items", c) for c in _chunk_text("\n".join(lines))]
    window: list[str] = []
    words, first = 0, "00:00:00"
    segments = payload.get("transcript")
    for seg in segments if isinstance(segments, list) else []:
        if not isinstance(seg, dict) or not str(seg.get("text") or "").strip():
            continue
        line = f"{seg.get('speaker') or 'Speaker'}: {str(seg['text']).strip()}"
        n = len(line.split())
        if window and words + n > PASSAGE_MAX_TOKENS:
            units.append((f"{base} › Transcript {first}", "\n".join(window)))
            window, words = [], 0
        if not window:
            first = _hms(seg.get("timestamp"))
        window.append(line)
        words += n
    if window:
        units.append((f"{base} › Transcript {first}", "\n".join(window)))
    return _number(units)


def _candidates(db: Session, started_at: datetime) -> tuple[list[SessionCand], dict[int, CourseCand]]:
    rows = db.execute(
        select(CourseSession.id, CourseSession.course_id, CourseSession.starts_at, CourseSession.ends_at)
        .where(CourseSession.cancelled.is_(False),
               CourseSession.starts_at >= started_at - timedelta(days=1),
               CourseSession.starts_at <= started_at + timedelta(days=1))
    ).all()
    sessions = [SessionCand(i, c, s, e) for i, c, s, e in rows]
    courses = {c.id: CourseCand(c.id, c.name, c.instructor) for c in db.scalars(
        select(Course).where(Course.nexus_id.is_not(None), Course.merged_into_id.is_(None)))}
    return sessions, courses


def ingest(db: Session, payload: dict[str, Any]) -> bool:
    """Upsert one Circleback meeting; returns True when it was matched to a lecture. Idempotent."""
    from api.find.index import upsert_document

    mid = str(payload["id"])
    name = str(payload.get("name") or "Meeting").strip() or "Meeting"
    started = _parse_dt(payload.get("createdAt"))
    doc = db.scalars(select(Document).where(Document.source_type == SOURCE, Document.source_id == mid)).first()
    session_id: int | None = (doc.extra or {}).get("session_id") if doc is not None else None
    course_name = course_term = None
    if session_id is not None and doc is not None:
        course_name, course_term = doc.course, doc.term  # already placed (maybe by hand): keep it
    else:
        sessions, courses = _candidates(db, started)
        session_id = match_meeting(name, started, sessions, courses)
        if session_id is not None:
            sess = db.get(CourseSession, session_id)
            course = db.get(Course, sess.course_id) if sess is not None else None
            if course is not None:
                course_name, course_term = course.name, course.term
            else:
                session_id = None
    if doc is None:
        doc = Document(source_type=SOURCE, source_id=mid, title=name)
        db.add(doc)
    doc.course, doc.term, doc.doc_type, doc.tags_locked = course_name, course_term, "meeting_notes", True
    db.flush()
    extra: dict[str, Any] = {
        "circleback_id": mid, "started_at": started.isoformat(), "duration_s": payload.get("duration"),
        "attendees": [_person(a) for a in payload.get("attendees") or [] if isinstance(a, dict)],
        "tags": [str(t) for t in payload.get("tags") or []], "ical_uid": payload.get("icalUid"),
        "action_items": normalise_action_items(payload.get("actionItems")),
        "url": payload.get("url") or f"https://circleback.ai/meetings/{mid}",
        "notes_md": str(payload.get("notes") or ""), "session_id": session_id,
    }
    ref = DocumentRef(SOURCE, mid, name, modified_at=started, link=str(extra["url"]), path=f"Circleback › {name}",
                      extra=extra)
    upsert_document(db, ref, build_passages(name, payload), personal=True)
    log.info("circleback meeting id=%s matched=%s passages=%d", mid, session_id is not None,
             len(doc.passages))
    return session_id is not None


def parse_body(raw: bytes) -> dict[str, Any] | None:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) and data.get("id") not in (None, "") else None
