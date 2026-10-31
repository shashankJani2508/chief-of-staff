"""Builds the Courses tab: CourseCard, Lecture (with grouped materials, recording, summary, my notes).

All grouping is plain code (never the LLM):
- a Nexus document is classified by its Nexus topic title first ("Pre-Reads", "Post Reads", "Decks",
  "Resources", "<Name>'s Resources", "Class Recordings", "Outlines"), then by file type, then by title;
- it belongs to the lecture whose IST day is the latest on or before the day it was published (documents
  published before the first lecture go to lecture 1); a file name containing `-L<number>` wins; an
  undated document, or one whose topic is "Outlines", is course-wide;
- a recording belongs to the lecture on the same IST date;
- summaries (Circleback) and handwritten notes belong to the lecture named by `extra.session_id`.
Queries are per course / per list, never per lecture.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.courses.schemas import (
    ActionItem,
    Attachment,
    CourseCard,
    CourseDetail,
    CoursesOut,
    HandNote,
    Lecture,
    NextLecture,
    NoteAI,
    Person,
    PickerCourse,
    PickerLecture,
    Recording,
    Summary,
    TermGroup,
    UnsortedCount,
    UnsortedOut,
)
from api.dates import fmt_time, to_ist
from api.models import Document, Passage
from api.models.revise import Course, CourseSession
from api.schemas import Section

TERM_ORDER = {"pre-term": 0, "pre term": 0, "preterm": 0}
_DAY = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LNUM = re.compile(r"-L(\d{1,3})(?!\d)", re.IGNORECASE)
_PRE = re.compile(r"pre[- ]?reads?", re.IGNORECASE)
_POST = re.compile(r"post[- ]?reads?", re.IGNORECASE)

GROUP_ORDER = ("pre_reads", "slides", "post_reads", "resources", "other")
GROUP_TITLES = {"pre_reads": "Pre-reads", "slides": "Slides", "post_reads": "Post-reads",
                "resources": "Resources", "other": "Other"}
COURSE_WIDE_ORDER = ("outlines", "pre_reads", "slides", "post_reads", "resources", "other", "recording")
COURSE_WIDE_TITLES = {**GROUP_TITLES, "outlines": "Course outline", "recording": "Class recordings"}


# ---- formatting ---------------------------------------------------------------------------------


def _utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def day_label(dt: datetime) -> str:
    d = to_ist(dt)
    return f"{_DAY[d.weekday()]} {d.day} {_MON[d.month - 1]}"


def time_label(dt: datetime) -> str:
    return f"{day_label(dt)} · {fmt_time(dt)}"


def range_label(start: datetime, end: datetime) -> str:
    a, b = fmt_time(start), fmt_time(end)
    if a[-2:] == b[-2:]:
        a = a[:-3]
    return f"{day_label(start)} · {a}–{b}"


def ist_day(dt: datetime) -> date:
    return to_ist(dt).date()


# ---- classification -----------------------------------------------------------------------------


def classify(doc: Document) -> str:
    """pre_reads | slides | post_reads | resources | outlines | recording."""
    extra = doc.extra or {}
    topic = str(extra.get("topic") or "").lower()
    if doc.source_id.startswith("recording:") or "recording" in topic:
        return "recording"
    if "outline" in topic:
        return "outlines"
    if _PRE.search(topic):
        return "pre_reads"
    if _POST.search(topic):
        return "post_reads"
    if "deck" in topic:
        return "slides"
    if "resources" in topic:
        return "resources"
    if doc.doc_type == "slides":
        return "slides"
    title = doc.title or ""
    if _POST.search(title):
        return "post_reads"
    if _PRE.search(title):
        return "pre_reads"
    return "resources"


def _names(courses: list[Course]) -> dict[int, set[str]]:
    """course id -> lower-cased tag names (own name + aliases + merged courses' names)."""
    out: dict[int, set[str]] = {c.id: {c.name.lower(), *(a.lower() for a in c.aliases or [])} for c in courses}
    return out


def _with_merged(db: Session, names: dict[int, set[str]]) -> dict[int, set[str]]:
    for m in db.scalars(select(Course).where(Course.merged_into_id.in_(list(names)))):
        if m.merged_into_id in names:
            names[m.merged_into_id] |= {m.name.lower(), *(a.lower() for a in m.aliases or [])}
    return names


def active_nexus_courses(db: Session) -> list[Course]:
    return list(db.scalars(select(Course).where(Course.nexus_id.is_not(None), Course.merged_into_id.is_(None))
                           .order_by(Course.name)))


def _numbered(sessions: list[CourseSession]) -> dict[int, int]:
    """session id -> lecture number (chronological, cancelled ones are not numbered)."""
    live = sorted((s for s in sessions if not s.cancelled), key=lambda s: (s.starts_at, s.id))
    return {s.id: i for i, s in enumerate(live, start=1)}


def _sessions_by_course(db: Session, course_ids: list[int]) -> dict[int, list[CourseSession]]:
    out: dict[int, list[CourseSession]] = defaultdict(list)
    for s in db.scalars(select(CourseSession).where(CourseSession.course_id.in_(course_ids))
                        .order_by(CourseSession.starts_at, CourseSession.id)):
        out[s.course_id].append(s)
    return out


# ---- summaries ----------------------------------------------------------------------------------


def _circleback_docs(db: Session, term: str | None = None, names: set[str] | None = None) -> list[Document]:
    q = select(Document).where(Document.source_type == "circleback", Document.deleted_at.is_(None),
                               Document.dismissed_at.is_(None))
    if names is not None:
        q = q.where(func.lower(Document.course).in_(names), func.lower(Document.term) == (term or "").lower())
    return list(db.scalars(q))


def summary_of(doc: Document) -> Summary:
    e = doc.extra or {}
    try:
        at: datetime | None = _utc(datetime.fromisoformat(str(e["started_at"])))
    except (KeyError, ValueError):
        at = doc.modified_at
    dur = e.get("duration_s")
    return Summary(
        document_id=doc.id, title=doc.title, at=_utc(at) if at else None,
        label=time_label(at) if at else None,
        duration_min=round(float(dur) / 60) if isinstance(dur, int | float) else None,
        notes_md=str(e.get("notes_md") or ""),
        action_items=[ActionItem(**a) for a in e.get("action_items") or [] if isinstance(a, dict)],
        attendees=[Person(**p) for p in e.get("attendees") or [] if isinstance(p, dict)],
        url=e.get("url"), dismiss_url=f"/api/documents/{doc.id}/dismiss",
    )


# ---- hand notes ---------------------------------------------------------------------------------


def hand_note_of(doc: Document) -> HandNote:
    e: dict[str, Any] = doc.extra or {}
    try:
        created = _utc(datetime.fromisoformat(str(e["created_at"])))
    except (KeyError, ValueError):
        created = _utc(doc.created_at)
    raw_ai = e.get("ai")
    ai: dict[str, Any] = raw_ai if isinstance(raw_ai, dict) else {}
    return HandNote(
        id=doc.id, lecture_id=e.get("session_id"), label=str(e.get("label") or doc.title), created_at=created,
        image_url=f"/api/courses/notes/{doc.id}/image", blocks=e.get("blocks") or [],
        edited=bool(e.get("edited")), ai=NoteAI(model=ai.get("model"), free_tier=bool(ai.get("free_tier", True))),
        dismiss_url=f"/api/documents/{doc.id}/dismiss",
    )


# ---- cards --------------------------------------------------------------------------------------


def _card(c: Course, sessions: list[CourseSession], materials: int, summaries: int, now: datetime) -> CourseCard:
    live = [s for s in sessions if not s.cancelled]
    upcoming = sorted((s for s in live if _utc(s.ends_at) > now), key=lambda s: s.starts_at)
    nxt = NextLecture(starts_at=_utc(upcoming[0].starts_at), label=time_label(upcoming[0].starts_at)) \
        if upcoming else None
    return CourseCard(
        id=c.id, name=c.name, instructor=c.instructor, instructor_linkedin=c.instructor_linkedin,
        kind="other" if c.kind == "other" else "core", term=c.term, starts_on=c.starts_on, ends_on=c.ends_on,
        lectures=len(live), upcoming=len(upcoming), materials=materials, summaries=summaries, next_lecture=nxt,
    )


def _term_key(term: str) -> tuple[int, int, str]:
    low = term.lower()
    if low in TERM_ORDER:
        return (0, 0, low)
    m = re.search(r"(\d+)", term)
    return (1, int(m.group(1)) if m else 99, low)


def list_courses(db: Session, now: datetime | None = None) -> CoursesOut:
    now = now or datetime.now(UTC)
    courses = active_nexus_courses(db)
    ids = [c.id for c in courses]
    names = _with_merged(db, _names(courses))
    sessions = _sessions_by_course(db, ids)
    counts: dict[tuple[str, str], int] = {}
    for term, name, n in db.execute(
        select(func.lower(Document.term), func.lower(Document.course), func.count())
        .where(Document.source_type == "nexus", Document.course.is_not(None), Document.deleted_at.is_(None),
               Document.dismissed_at.is_(None)).group_by(func.lower(Document.term), func.lower(Document.course))
    ):
        counts[(str(term or ""), str(name))] = int(n)
    session_course = {s.id: s.course_id for lst in sessions.values() for s in lst}
    summaries: dict[int, int] = defaultdict(int)
    unsorted = 0
    for d in _circleback_docs(db):
        sid = (d.extra or {}).get("session_id")
        if sid in session_course:
            summaries[session_course[sid]] += 1
        else:
            unsorted += 1
    groups: dict[str, list[CourseCard]] = defaultdict(list)
    for c in courses:
        mats = sum(v for (t, nm), v in counts.items() if t == c.term.lower() and nm in names[c.id])
        groups[c.term].append(_card(c, sessions.get(c.id, []), mats, summaries.get(c.id, 0), now))
    terms = [TermGroup(term=t, courses=sorted(cs, key=lambda x: x.name.lower()))
             for t, cs in sorted(groups.items(), key=lambda kv: _term_key(kv[0]))]
    return CoursesOut(terms=terms, unsorted=UnsortedCount(count=unsorted))


# ---- course page --------------------------------------------------------------------------------


@dataclass
class _Placed:
    lecture: dict[int, list[Document]]
    recording: dict[int, Document]
    course_wide: list[tuple[str, Document]]


def _file_names(db: Session, docs: list[Document]) -> dict[int, str]:
    """doc id -> its first passage text (holds "File: <name>."), only to spot `-L<number>` file names."""
    if not docs:
        return {}
    rows = db.execute(select(Passage.document_id, Passage.text)
                      .where(Passage.document_id.in_([d.id for d in docs]), Passage.position == 0))
    return {int(i): str(t) for i, t in rows}


def place_documents(db: Session, docs: list[Document], sessions: list[CourseSession]) -> _Placed:
    numbers = _numbered(sessions)
    live = sorted((s for s in sessions if not s.cancelled), key=lambda s: (s.starts_at, s.id))
    by_day: dict[date, CourseSession] = {}  # first lecture of each IST day
    for s in live:
        by_day.setdefault(ist_day(s.starts_at), s)
    days = sorted(by_day)
    by_number = {n: sid for sid, n in numbers.items()}
    files = _file_names(db, docs)
    placed = _Placed(defaultdict(list), {}, [])
    for doc in sorted(docs, key=lambda d: (d.modified_at or datetime.min.replace(tzinfo=UTC), d.id)):
        kind = classify(doc)
        if kind == "outlines" or not live:
            placed.course_wide.append((kind, doc))
            continue
        if kind == "recording":
            if doc.modified_at is None:
                placed.course_wide.append((kind, doc))
                continue
            day = ist_day(doc.modified_at)
            target = by_day.get(day)
            if target is not None and target.id not in placed.recording:
                placed.recording[target.id] = doc
            else:
                placed.course_wide.append((kind, doc))
            continue
        m = _LNUM.search(f"{doc.title} {files.get(doc.id, '')}")
        if m and int(m.group(1)) in by_number:
            placed.lecture[by_number[int(m.group(1))]].append(doc)
        elif doc.modified_at is None:
            placed.course_wide.append((kind, doc))
        else:
            day = ist_day(doc.modified_at)
            before = [d for d in days if d <= day]
            placed.lecture[by_day[before[-1] if before else days[0]].id].append(doc)
    return placed


def _sections(pairs: list[tuple[str, Document]], order: tuple[str, ...], titles: dict[str, str]) -> list[Section]:
    from api.find.index import document_to_item

    buckets: dict[str, list[Document]] = defaultdict(list)
    for kind, doc in pairs:
        buckets[kind if kind in titles else "other"].append(doc)
    return [Section(key=k, title=titles[k], items=[document_to_item(d) for d in buckets[k]])
            for k in order if buckets.get(k)]


def _attachments(raw: Any) -> list[Attachment]:
    return [Attachment(title=str(a["title"]), url=str(a["url"])) for a in raw or []
            if isinstance(a, dict) and a.get("title") and a.get("url")]


def course_detail(db: Session, course_id: int, now: datetime | None = None) -> CourseDetail | None:
    now = now or datetime.now(UTC)
    course = db.get(Course, course_id)
    if course is None or course.nexus_id is None:
        return None
    if course.merged_into_id:
        course = db.get(Course, course.merged_into_id) or course
    names = _with_merged(db, _names([course]))[course.id]
    sessions = _sessions_by_course(db, [course.id]).get(course.id, [])
    numbers = _numbered(sessions)
    term = course.term
    docs = list(db.scalars(select(Document).where(
        Document.source_type == "nexus", func.lower(Document.course).in_(names),
        func.lower(Document.term) == term.lower(), Document.dismissed_at.is_(None),
        Document.deleted_at.is_(None))))
    placed = place_documents(db, docs, sessions)
    summary_by_session: dict[int, Document] = {}
    for d in sorted(_circleback_docs(db, term, names), key=lambda d: str((d.extra or {}).get("started_at"))):
        sid = (d.extra or {}).get("session_id")
        if isinstance(sid, int):
            summary_by_session[sid] = d  # latest wins
    notes_by_session: dict[int, list[Document]] = defaultdict(list)
    for d in db.scalars(select(Document).where(
            Document.source_type == "notes", func.lower(Document.course).in_(names),
            func.lower(Document.term) == term.lower(), Document.dismissed_at.is_(None),
            Document.deleted_at.is_(None)).order_by(Document.id.desc())):
        sid = (d.extra or {}).get("session_id")
        if isinstance(sid, int):
            notes_by_session[sid].append(d)
    lectures: list[Lecture] = []
    for s in sessions:
        status = "cancelled" if s.cancelled else ("past" if _utc(s.ends_at) <= now else "upcoming")
        rec = placed.recording.get(s.id)
        summ = summary_by_session.get(s.id)
        lectures.append(Lecture(
            id=s.id, number=numbers.get(s.id), title=s.title, starts_at=_utc(s.starts_at), ends_at=_utc(s.ends_at),
            label=range_label(s.starts_at, s.ends_at), status=status,  # type: ignore[arg-type]
            room=s.room, meeting_link=s.meeting_link, attendance_required=s.attendance_required, notes=s.notes,
            attachments=_attachments(s.attachments),
            recording=Recording(title=rec.title, url=rec.link) if rec is not None and rec.link else None,
            groups=_sections([(classify(d), d) for d in placed.lecture.get(s.id, [])], GROUP_ORDER, GROUP_TITLES),
            my_notes=[hand_note_of(d) for d in notes_by_session.get(s.id, [])],
            summary=summary_of(summ) if summ is not None else None,
        ))
    mats = len(docs)
    card = _card(course, sessions, mats, sum(1 for s in sessions if s.id in summary_by_session), now)
    return CourseDetail(course=card, lectures=lectures,
                        course_wide=_sections(placed.course_wide, COURSE_WIDE_ORDER, COURSE_WIDE_TITLES))


def unsorted(db: Session) -> UnsortedOut:
    courses = active_nexus_courses(db)
    sessions = _sessions_by_course(db, [c.id for c in courses])
    known = {s.id for lst in sessions.values() for s in lst}
    docs = [d for d in _circleback_docs(db) if (d.extra or {}).get("session_id") not in known]
    picker: list[PickerCourse] = []
    for c in sorted(courses, key=lambda c: (_term_key(c.term), c.name.lower())):
        lst = sessions.get(c.id, [])
        nums = _numbered(lst)
        items = [PickerLecture(id=s.id, label=time_label(s.starts_at), number=nums[s.id])
                 for s in lst if not s.cancelled]
        if items:
            picker.append(PickerCourse(course_id=c.id, name=c.name, term=c.term, lectures=items))
    docs.sort(key=lambda d: str((d.extra or {}).get("started_at")), reverse=True)
    return UnsortedOut(summaries=[summary_of(d) for d in docs], picker=picker)


def attach_summary(db: Session, lecture_id: int, document_id: int, now: datetime | None = None) -> Lecture | None:
    sess = db.get(CourseSession, lecture_id)
    doc = db.get(Document, document_id)
    if sess is None or doc is None or doc.source_type != "circleback":
        return None
    course = db.get(Course, sess.course_id)
    if course is None:
        return None
    extra = dict(doc.extra or {})
    extra["session_id"] = sess.id
    doc.extra = extra
    doc.course, doc.term, doc.tags_locked = course.name, course.term, True
    db.flush()
    detail = course_detail(db, course.id, now)
    return next((lec for lec in detail.lectures if lec.id == lecture_id), None) if detail else None
