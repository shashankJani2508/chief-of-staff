"""Course and term catalogue (PROMPT 4 Step A).

Courses come from document tags (distinct term + course, source "tags") plus manual entries. Nexus
course lists are not used yet: the Nexus method is still open (docs/NEXUS.md), so source "nexus" is
never written here. Matching free text uses aliases first (exact, case-insensitive), then rapidfuzz on
names; two or more plausible matches are returned as candidates so the handler shows chips. We never
guess silently. Rename / merge / alias changes live only in this app.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import Document
from api.models.revise import Course

log = logging.getLogger("cos.revise")

FUZZY_MIN = 75  # rapidfuzz score (0-100) a name needs to count as a plausible match
FUZZY_TIE = 8  # candidates within this many points of the best are "also plausible" -> chips
_SMALL_WORDS = {"and", "of", "the", "for", "in", "to", "&", "a", "an"}
_TERM_RE = re.compile(r"\b(?:term|t)\s*-?\s*(\d{1,2})\b", re.IGNORECASE)
_NOISE = re.compile(
    r"\b(revise|revision|pack|go|through|everything|all|from|for|my|me|material|materials|notes|"
    r"subject|course|please|the|of|in)\b",
    re.IGNORECASE,
)


def initialism(name: str) -> str | None:
    """'Financial Statement Analysis' -> 'FSA'. Only for names with 2+ significant words."""
    words = [w for w in re.split(r"[\s\-/]+", name) if w and w.lower() not in _SMALL_WORDS]
    if len(words) < 2:
        return None
    return "".join(w[0].upper() for w in words if w[0].isalnum()) or None


def normalise_term(raw: str | None) -> str | None:
    if not raw:
        return None
    m = _TERM_RE.search(raw)
    return f"Term {int(m.group(1))}" if m else raw.strip() or None


def split_term(text: str) -> tuple[str | None, str]:
    """('term 1 accounting') -> ('Term 1', 'accounting')."""
    m = _TERM_RE.search(text)
    term = f"Term {int(m.group(1))}" if m else None
    rest = _TERM_RE.sub(" ", text) if m else text
    rest = re.sub(r"\s+", " ", _NOISE.sub(" ", rest)).strip(" ·,-")
    return term, rest


def active_courses(db: Session, term: str | None = None) -> list[Course]:
    q = select(Course).where(Course.merged_into_id.is_(None))
    if term:
        q = q.where(func.lower(Course.term) == term.lower())
    return list(db.scalars(q.order_by(Course.term, Course.name)))


def _known_names(c: Course) -> set[str]:
    return {c.name.lower(), *(a.lower() for a in (c.aliases or []))}


def rebuild_from_tags(db: Session) -> int:
    """Add a course for every (term, course) tag pair not already known by name or alias. Returns new rows."""
    pairs = db.execute(
        select(Document.term, Document.course)
        .where(Document.course.is_not(None), Document.term.is_not(None), Document.deleted_at.is_(None))
        .distinct()
    ).all()
    existing = list(db.scalars(select(Course)))
    added = 0
    for term, name in pairs:
        if not term or not name:
            continue
        if any(c.term.lower() == term.lower() and name.lower() in _known_names(c) for c in existing):
            continue
        short = initialism(name)
        c = Course(term=term, name=name, aliases=[short] if short else [], source="tags")
        db.add(c)
        existing.append(c)
        added += 1
    if added:
        db.flush()
        log.info("catalogue rebuilt added=%d", added)
    return added


def course_tag_names(db: Session, course: Course) -> set[str]:
    """Lower-cased tag names whose documents belong to this course (own names + merged courses)."""
    names = _known_names(course)
    for m in db.scalars(select(Course).where(Course.merged_into_id == course.id)):
        names |= _known_names(m)
    return names


@dataclass
class CourseMatch:
    course: Course | None = None
    candidates: list[Course] = field(default_factory=list)  # 2+ plausible -> chips
    term: str | None = None
    query: str = ""


def match_course(db: Session, text: str, term: str | None = None) -> CourseMatch:
    found_term, query = split_term(text or "")
    term = normalise_term(term) or found_term
    courses = active_courses(db, term)
    res = CourseMatch(term=term, query=query)
    if not query or not courses:
        return res
    q = query.lower()
    q_tokens = set(re.findall(r"[a-z0-9&]+", q))
    exact = [c for c in courses if q == c.name.lower() or any(a.lower() in q_tokens or a.lower() == q
                                                               for a in (c.aliases or []))]
    if len(exact) == 1:
        res.course = exact[0]
        return res
    if len(exact) > 1:
        res.candidates = exact
        return res
    scored = sorted(
        ((max(fuzz.token_set_ratio(q, c.name.lower()), fuzz.WRatio(q, c.name.lower())), c) for c in courses),
        key=lambda t: t[0], reverse=True,
    )
    plausible = [c for s, c in scored if s >= FUZZY_MIN and s >= scored[0][0] - FUZZY_TIE]
    if len(plausible) == 1:
        res.course = plausible[0]
    elif plausible:
        res.candidates = plausible
    return res


# ---- Settings -> Courses (app-local only) --------------------------------------------------------


def add_manual(db: Session, term: str, name: str) -> Course:
    term = normalise_term(term) or term
    short = initialism(name)
    c = Course(term=term, name=name.strip(), aliases=[short] if short else [], source="manual")
    db.add(c)
    db.flush()
    return c


def rename(db: Session, course: Course, new_name: str) -> Course:
    old = course.name
    course.name = new_name.strip()
    # Keep the old name as an alias so documents tagged with it stay in the pack.
    if old.lower() not in {a.lower() for a in course.aliases or []} and old.lower() != course.name.lower():
        course.aliases = [*(course.aliases or []), old]
    db.flush()
    return course


def add_alias(db: Session, course: Course, alias: str) -> Course:
    alias = alias.strip()
    if alias and alias.lower() not in {a.lower() for a in course.aliases or []}:
        course.aliases = [*(course.aliases or []), alias]
        db.flush()
    return course


def merge(db: Session, course: Course, into: Course) -> Course:
    if course.id == into.id:
        raise ValueError("cannot merge a course into itself")
    course.merged_into_id = into.id
    db.flush()
    return into


def catalogue(db: Session) -> dict[str, list[dict[str, object]]]:
    """{terms: [{term, courses: [{id, name, aliases, count}]}]} for GET /api/revise/catalogue."""
    rebuild_from_tags(db)
    counts: dict[tuple[str, str], int] = {}
    for term, name, n in db.execute(
        select(Document.term, Document.course, func.count())
        .where(Document.course.is_not(None), Document.deleted_at.is_(None), Document.dismissed_at.is_(None))
        .group_by(Document.term, Document.course)
    ):
        counts[(str(term or "").lower(), str(name).lower())] = int(n)
    terms: dict[str, list[dict[str, object]]] = {}
    for c in active_courses(db):
        names = course_tag_names(db, c)
        n = sum(v for (t, nm), v in counts.items() if t == c.term.lower() and nm in names)
        terms.setdefault(c.term, []).append({"id": c.id, "name": c.name, "aliases": list(c.aliases or []),
                                             "count": n})
    return {"terms": [{"term": t, "courses": cs} for t, cs in sorted(terms.items())]}  # type: ignore[dict-item]
