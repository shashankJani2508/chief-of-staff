"""Nexus course content -> the FIND index (source "nexus"), tagged with course + term for Revise.

Reads only, through api/sources/nexus_mcp.py (list_courses, get_course_content, get_material):
- text materials: the full text (get_material) is split into passages with an exact location
  `Nexus "<course>" › <topic> › <title>`;
- files, links and recordings: one short passage (title, kind, topic, file name, link) so they are
  findable and show up in revision packs. Their bytes are never downloaded: Nexus opens uploaded files
  from the course page, so the row links there.
Course / term / doc_type come from Nexus itself and are locked (tags_locked), so nothing guesses them.

Resumable like every other source: a run stops after SYNC_TIME_BUDGET_S, keeps what it saved, and the
next run skips items that are already stored. "nexus_content_partial" tells the timer to continue at once.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Document, Setting
from api.parsing import ParsedPassage
from api.scheduler import job
from api.sources.base import DocumentRef, flag_enabled

log = logging.getLogger("cos.nexus.content")

SOURCE = "nexus"
PARTIAL_KEY = "nexus_content_partial"
_SLIDE_TYPES = ("ppt", "pptx", "key", "presentation")


def doc_type_for(item: dict[str, Any]) -> str:
    """Map a Nexus item to one of api.models.DOC_TYPES (Revise's groups)."""
    if item.get("type") == "recording":
        return "session_notes"
    ftype = f"{item.get('fileType') or ''} {item.get('fileName') or ''}".lower()
    if any(t in ftype for t in _SLIDE_TYPES):
        return "slides"
    return {"preread": "pre_read", "outline": "session_notes"}.get(str(item.get("category") or ""), "other")


def _modified(item: dict[str, Any]) -> datetime | None:
    raw = item.get("date")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw)).replace(tzinfo=UTC)
    except ValueError:
        return None


def _location(course: str, topic: str, title: str) -> str:
    return f'Nexus "{course}" › {topic} › {title}'


def metadata_passage(course: str, term: str, topic: str, item: dict[str, Any]) -> list[ParsedPassage]:
    kind = item.get("kind") or item.get("type") or "item"
    bits = [f'{item.get("title") or "Untitled"} ({item.get("category") or item.get("type")}, {kind})',
            f"Course: {course} ({term}). Topic: {topic}."]
    if item.get("fileName"):
        bits.append(f"File: {item['fileName']}.")
    if item.get("sessionNumber"):
        bits.append(f"Session {item['sessionNumber']}.")
    bits.append("Open it on Nexus from the course page.")
    return [ParsedPassage(_location(course, topic, str(item.get("title") or "Untitled")), " ".join(bits), 0)]


def text_passages(course: str, topic: str, title: str, text: str) -> list[ParsedPassage]:
    from api.parsing.extract import _chunk_text, _number

    return list(_number((_location(course, topic, title), chunk) for chunk in _chunk_text(text)))


def _tag(db: Session, ref: DocumentRef, course: str, term: str, doc_type: str) -> Document:
    """Create or update the document row with Nexus's own, locked tags before it is indexed."""
    doc = db.scalars(select(Document).where(Document.source_type == SOURCE, Document.source_id == ref.source_id)
                     ).first()
    if doc is None:
        doc = Document(source_type=SOURCE, source_id=ref.source_id, title=ref.title)
        db.add(doc)
    doc.course, doc.term, doc.doc_type, doc.tags_locked = course, term, doc_type, True
    db.flush()
    return doc


def sync_content(db: Session, client: Any, *, budget_s: float | None = None,
                 clock: Any = time.monotonic) -> dict[str, int]:
    from api.find.index import upsert_document

    started = clock()
    deadline = started + (get_settings().sync_time_budget_s if budget_s is None else budget_s)
    stats = {"courses": 0, "indexed": 0, "skipped": 0, "remaining": 0}
    existing = {sid for (sid,) in db.execute(select(Document.source_id).where(
        Document.source_type == SOURCE, Document.deleted_at.is_(None)))}
    todo: list[tuple[DocumentRef, str, str, str, dict[str, Any], str]] = []
    for course in client.call("list_courses").get("courses", []):
        term = str(course.get("term") or "Other")
        content = client.call("get_course_content", {"courseId": course["id"]})
        stats["courses"] += 1
        for c in content.get("courses", []):
            for topic in c.get("topics", []):
                for item in topic.get("items", []):
                    if item.get("type") not in ("material", "recording"):  # sessions are calendar, not content
                        continue
                    sid = f'{item["type"]}:{item["id"]}'
                    if sid in existing:
                        stats["skipped"] += 1
                        continue
                    title = str(item.get("title") or "Untitled")
                    ref = DocumentRef(
                        SOURCE, sid, title, modified_at=_modified(item),
                        link=item.get("link") or c.get("coursePage"),
                        path=f'Nexus › {term} › {c["course"]} › {topic.get("title")}',
                        extra={"course": c["course"], "term": term, "topic": topic.get("title"),
                               "category": item.get("category"), "kind": item.get("kind")},
                    )
                    todo.append((ref, c["course"], term, str(topic.get("title") or ""), item,
                                 doc_type_for(item)))
    for i, (ref, course_name, term, topic, item, doc_type) in enumerate(todo):
        if clock() > deadline:
            stats["remaining"] = len(todo) - i
            break
        if item.get("type") == "material" and item.get("kind") == "text":
            material = client.call("get_material", {"materialId": item["id"]})
            passages = text_passages(course_name, topic, ref.title, str(material.get("text") or "")) \
                or metadata_passage(course_name, term, topic, item)
        else:
            passages = metadata_passage(course_name, term, topic, item)
        _tag(db, ref, course_name, term, doc_type)
        upsert_document(db, ref, passages, personal=True)
        stats["indexed"] += 1
    return stats


def set_partial(db: Session, partial: bool) -> None:
    row = db.get(Setting, PARTIAL_KEY)
    if row is None:
        db.add(Setting(key=PARTIAL_KEY, value=partial))
    else:
        row.value = partial


@job("sync_nexus_content", minutes=30)
def sync_nexus_content_job(db: Session) -> None:
    from api.sources.nexus_mcp import NexusClient

    url = get_settings().nexus_mcp_url
    if not flag_enabled(SOURCE) or not url:
        return
    with NexusClient(url) as client:
        stats = sync_content(db, client)
    set_partial(db, stats["remaining"] > 0)
    log.info("nexus content sync courses=%d indexed=%d skipped=%d remaining=%d", stats["courses"],
             stats["indexed"], stats["skipped"], stats["remaining"])
