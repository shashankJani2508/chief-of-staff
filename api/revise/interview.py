"""Interview prep packs (PROMPT 4 Step D).

Groups, in this fixed order (empty groups hidden; a document appears in the first group that wants it):
  1. My CV: the latest doc_type "cv" by modified date; its description lists the other versions.
  2. Relevant projects: FIND hybrid search (search_documents) against "<role> <company>".
  3. About <company> in my files: emails, notes and meetings whose title or text mentions the company.
  4. Past interview notes: doc_type "interview_notes" or "interview" in the title.
  5. Talking points: cited bullets built ONLY from groups 1-4 (same evidence gate as Key points).
"From the web" is NOT implemented: web research is opt-in and off (Shashank's default is "my
documents only"), so packs contain only his own documents and no web group is ever emitted.

Cached 7 days under "interview:<sha256 of company|role>" (with the pack's hidden set in docs_hash).
Calendar pre-fill: events titled "...interview..." in the next 14 days suggest a company as a chip;
nothing is built until he taps it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from api.models import Document, Item
from api.revise.packs import docs_hash, hidden_ids, pack_row, read_cache, write_cache
from api.schemas import DescField, PackResult, Section

log = logging.getLogger("cos.revise")

CACHE_DAYS = 7
CALENDAR_DAYS = 14
PROJECT_LIMIT = 8
_NOT_PROJECTS = {"cv", "email", "meeting_notes", "interview_notes", "personal_note"}
_MENTION_TYPES = {"email", "meeting_notes", "personal_note"}
_MENTION_SOURCES = {"gmail", "granola", "keep"}


def interview_key(company: str, role: str) -> str:
    raw = f"{company.strip().lower()}|{role.strip().lower()}"
    return "interview:" + hashlib.sha256(raw.encode()).hexdigest()[:40]


def _live_docs(db: Session) -> list[Document]:
    return list(db.scalars(
        select(Document).where(Document.dismissed_at.is_(None), Document.deleted_at.is_(None))
        .options(selectinload(Document.passages))
    ))


def _fmt(dt: datetime | None) -> str:
    if dt is None:
        return "date unknown"
    from api.dates import fmt_date

    return fmt_date(dt)


def _mentions(doc: Document, company: str) -> bool:
    pat = re.compile(r"\b" + re.escape(company.lower()) + r"\b")
    if pat.search((doc.title or "").lower()):
        return True
    return any(pat.search(p.text.lower()) for p in doc.passages)


def build_interview_pack(db: Session, company: str, role: str = "", *, force: bool = False) -> PackResult:
    started = time.monotonic()
    company, role = company.strip(), role.strip()
    key = interview_key(company, role)
    hidden = hidden_ids(db, key)
    # Any change to his live documents (new, edited, deleted) invalidates the 7-day cache early.
    corpus = ";".join(f"{i}:{h or ''}" for i, h in db.execute(
        select(Document.id, Document.content_hash)
        .where(Document.dismissed_at.is_(None), Document.deleted_at.is_(None)).order_by(Document.id)))
    want = docs_hash([], hidden, extra=f"{company.lower()}|{role.lower()}|{corpus}")
    if not force:
        cached = read_cache(db, key, want)
        if cached is not None:
            cached.timing_ms = {**cached.timing_ms, "cache_ms": int((time.monotonic() - started) * 1000)}
            return cached

    docs = [d for d in _live_docs(db) if d.id not in hidden]
    used: set[int] = set()
    timing: dict[str, int] = {}
    sections: list[Section] = []
    source_docs: list[Document] = []

    def add(key_: str, title: str, members: list[Document]) -> list[Document]:
        fresh = [d for d in members if d.id not in used]
        if not fresh:
            return []
        used.update(d.id for d in fresh)
        source_docs.extend(fresh)
        sections.append(Section(key=key_, title=title, items=[pack_row(d, key) for d in fresh]))
        timing.setdefault("first_row_ms", int((time.monotonic() - started) * 1000))
        return fresh

    # 1. My CV
    cvs = sorted((d for d in docs if d.doc_type == "cv"),
                 key=lambda d: d.modified_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    if cvs:
        add("my_cv", "My CV", [cvs[0]])
        row = sections[-1].items[0]
        row.description.fields.insert(0, DescField(
            label="Version", value=f"Latest of {len(cvs)}, modified {_fmt(cvs[0].modified_at)}"))
        if len(cvs) > 1:
            row.description.fields.insert(1, DescField(
                label="Other versions", value="; ".join(f"{d.title} ({_fmt(d.modified_at)})" for d in cvs[1:])))

    # 2. Relevant projects (FIND hybrid search; if FIND is unavailable the group is just empty)
    by_id = {d.id: d for d in docs}
    projects: list[Document] = []
    try:
        from api.find.search import search_documents

        hits = search_documents(db, f"{role} {company}".strip(), limit=PROJECT_LIMIT * 2,
                                doc_ids=list(by_id))
        projects = [by_id[h.document_id] for h in hits
                    if h.document_id in by_id and by_id[h.document_id].doc_type not in _NOT_PROJECTS][:PROJECT_LIMIT]
    except Exception as exc:
        log.warning("interview projects search failed type=%s", type(exc).__name__)
    add("projects", "Relevant projects", projects)

    # 3. About <company> in my files
    mentions = [d for d in docs if (d.doc_type in _MENTION_TYPES or d.source_type in _MENTION_SOURCES)
                and _mentions(d, company)]
    mentions.sort(key=lambda d: d.modified_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    add("about_company", f"About {company} in my files", mentions)

    # 4. Past interview notes
    notes = [d for d in docs if d.doc_type == "interview_notes" or "interview" in (d.title or "").lower()]
    notes.sort(key=lambda d: d.modified_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    add("past_notes", "Past interview notes", notes)

    # 5. Talking points: only from groups 1-4
    from api.revise.keypoints import cited_bullets

    topic = f"Interview with {company}" + (f" for {role}" if role else "")
    bullets = cited_bullets(source_docs, purpose="talking_points", topic=topic)
    if bullets:
        sections.append(Section(key="talking_points", title=f"Talking points ({len(bullets)})",
                                items=bullets, collapsed=True))

    timing["build_ms"] = int((time.monotonic() - started) * 1000)
    timing.setdefault("first_row_ms", timing["build_ms"])
    header = "Interview · " + company + (f" · {role}" if role else "") + f" · {len(source_docs)} items"
    result = PackResult(pack_key=key, header=header, sections=sections, timing_ms=timing)
    write_cache(db, key, "interview", result, want, expires_at=datetime.now(UTC) + timedelta(days=CACHE_DAYS))
    log.info("interview pack built docs=%d talking_points=%d build_ms=%d", len(source_docs), len(bullets),
             timing["build_ms"])
    return result


# ---- parsing + calendar pre-fill -----------------------------------------------------------------

_WITH_RE = re.compile(
    r"\b(?:with|at)\s+(?P<company>[A-Za-z0-9&.'\- ]+?)"
    r"(?:\s+(?:for|as)\s+(?:the\s+|a\s+|an\s+)?(?P<role>[A-Za-z0-9&/.'\- ]+?))?"
    r"(?:\s+(?:role|position|interview))?\s*[.?!]*$",
    re.IGNORECASE,
)
_PIPE_RE = re.compile(r"^\s*(?:/prep\s+)?(?P<company>[^|]+?)\s*\|\s*(?P<role>[^|]*)$", re.IGNORECASE)
_DAY_WORDS = re.compile(r"\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
                        r"mon|tue|wed|thu|fri|sat|sun|next week|this week)('s)?\b", re.IGNORECASE)


def parse_company_role(text: str) -> tuple[str | None, str | None]:
    """'prep me for the interview with Acme for product manager' -> ('Acme', 'product manager')."""
    t = (text or "").strip()
    m = _PIPE_RE.match(t)
    if m:
        return m.group("company").strip() or None, (m.group("role") or "").strip() or None
    m = _WITH_RE.search(t)
    if not m:
        return None, None
    company = _DAY_WORDS.sub("", m.group("company")).strip(" -'")
    role = (m.group("role") or "").strip() or None
    if not company or company.lower() in {"me", "my", "the", "interview"}:
        return None, role
    return company, role


_TITLE_STRIP = re.compile(r"\b(interview|interviews|round|call|with|for|at|\d+(st|nd|rd|th)?)\b|[-–—:|·()]",
                          re.IGNORECASE)


def company_from_event_title(title: str) -> str | None:
    rest = re.sub(r"\s+", " ", _TITLE_STRIP.sub(" ", title)).strip()
    return rest or None


def calendar_suggestions(db: Session, now: datetime | None = None) -> list[str]:
    """Companies from calendar events titled "...interview..." in the next 14 days (soonest first)."""
    now = now or datetime.now(UTC)
    rows = db.scalars(
        select(Item).where(Item.kind == "event", Item.dismissed_at.is_(None), Item.due_at.is_not(None),
                           Item.due_at >= now, Item.due_at <= now + timedelta(days=CALENDAR_DAYS))
        .order_by(Item.due_at)
    )
    out: list[str] = []
    for it in rows:
        if "interview" not in (it.title or "").lower():
            continue
        c = company_from_event_title(it.title)
        if c and c.lower() not in {x.lower() for x in out}:
            out.append(c)
    return out
