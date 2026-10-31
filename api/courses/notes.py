"""Handwritten lecture notes: photo -> faithful transcription (vision model) -> Document + passages.

Privacy: the original photo is stored encrypted (note_images). Under GEMINI_DATA_POLICY=fixtures_only the
photo is sent to the provider ONLY when this upload carries an explicit ai_consent=true (free-tier keys may
be used by Google to improve its products); background jobs never get that consent. Note text and image
bytes are never logged.
"""

from __future__ import annotations

import base64
import binascii
import logging
import struct
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.courses.blocks import Transcription, flatten
from api.llm import LLMError, get_llm, upload_consent
from api.models import Document
from api.models.revise import Course, CourseSession, NoteImage
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef

log = logging.getLogger("cos.notes")

SOURCE = "notes"
MAX_IMAGE_BYTES = 3_300_000  # decoded; base64 + JSON must stay under Vercel's 4.5 MB body limit
MAX_B64_CHARS = 4_500_000
MIMES = {"image/jpeg", "image/png", "image/webp"}

SYSTEM = """You transcribe a photo of a handwritten page into JSON blocks. You are a scribe, not an editor.
Rules, all strict:
- Transcribe ONLY what is visible on the page, in the same reading order. Add nothing.
- Keep the writer's own spelling, abbreviations, punctuation and language. Do not translate, correct or expand.
- NEVER summarise, rephrase, explain, add headings, titles, labels or commentary of your own.
- A word you cannot read is written exactly [?] and its block gets "uncertain": true. Never guess a word.
- Use the matching block type for what is drawn: bullet (with its level) for list points, keeping any written
  number or dash in text; checkbox for a drawn tick box (checked = ticked); box for text inside a drawn box or
  callout; table for a ruled table; tree for a mind map or hierarchy; diagram for flows with arrows that are
  not a tree; text for ordinary lines (style heading/underlined/struck only when the writer made it so).
- A sketch that is not text becomes one drawing block whose note is a short, neutral description. Never
  interpret what it means.
- Output only the JSON object described by the schema. Temperature is zero."""


# ---- upload validation --------------------------------------------------------------------------


def sniff_mime(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def image_size(data: bytes, mime: str) -> tuple[int | None, int | None]:
    try:
        if mime == "image/png":
            w, h = struct.unpack(">II", data[16:24])
            return int(w), int(h)
        if mime == "image/jpeg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    return int(w), int(h)
                i += 2 + struct.unpack(">H", data[i + 2 : i + 4])[0]
    except (struct.error, IndexError):
        pass
    return None, None


def decode_upload(image_b64: str, mime: str) -> bytes:
    if mime not in MIMES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG or WebP photos are accepted")
    if len(image_b64) > MAX_B64_CHARS:
        raise HTTPException(status_code=413, detail="Photo too large")
    try:
        data = base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="image_b64 is not valid base64") from None
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Photo too large")
    if sniff_mime(data) != mime:
        raise HTTPException(status_code=415, detail="The file is not the image type it says it is")
    return data


def consent_required(ai_consent: bool) -> bool:
    return get_settings().gemini_data_policy != "all" and not ai_consent


# ---- indexing -----------------------------------------------------------------------------------


def note_passages(label: str, transcription: Transcription) -> list[ParsedPassage]:
    from api.parsing.extract import _chunk_text, _number

    units: list[tuple[str, str]] = []
    for n, block in enumerate(transcription.blocks, start=1):
        text = "\n".join(line for line in flatten(block) if line.strip())
        units += [(f'Notes "{label}" › block {n}', chunk) for chunk in _chunk_text(text)]
    return _number(units)


def _index(db: Session, doc: Document, label: str, transcription: Transcription, extra: dict[str, Any]) -> None:
    from api.find.index import upsert_document

    ref = DocumentRef(SOURCE, doc.source_id, doc.title, modified_at=doc.modified_at, path=doc.path,
                      extra=extra)
    upsert_document(db, ref, note_passages(label, transcription), personal=True)


# ---- operations ---------------------------------------------------------------------------------


def _lecture_course(db: Session, lecture_id: int) -> tuple[CourseSession, Course]:
    sess = db.get(CourseSession, lecture_id)
    course = db.get(Course, sess.course_id) if sess is not None else None
    if sess is None or course is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    return sess, course


def transcribe(data: bytes, mime: str, *, consent: bool) -> Transcription:
    try:
        with upload_consent(consent):
            return get_llm().generate_json(
                purpose="notes_transcribe", system=SYSTEM,
                prompt="Transcribe this handwritten page exactly as written.", schema=Transcription,
                personal=True, tier="smart", images=[(data, mime)],
            )
    except (LLMError, ValidationError):
        raise HTTPException(status_code=502, detail="The AI could not transcribe this photo. Try a clearer, "
                                                    "well-lit photo.") from None


def create_note(db: Session, lecture_id: int, image_b64: str, mime: str, ai_consent: bool,
                label: str | None) -> Document:
    sess, course = _lecture_course(db, lecture_id)
    data = decode_upload(image_b64, mime)
    if consent_required(ai_consent):
        raise HTTPException(status_code=409, detail="consent_required")
    transcription = transcribe(data, mime, consent=ai_consent)
    now = datetime.now(UTC)
    label = (label or "").strip()[:120] or f"Notes · {_short(sess.starts_at)}"
    doc = Document(source_type=SOURCE, source_id=uuid.uuid4().hex, title=label, path=f"My notes › {course.name}")
    db.add(doc)
    doc.course, doc.term, doc.doc_type, doc.tags_locked = course.name, course.term, "personal_note", True
    doc.modified_at = now
    db.flush()
    s = get_settings()
    extra: dict[str, Any] = {
        "session_id": sess.id, "label": label, "blocks": transcription.model_dump(mode="json", by_alias=True)["blocks"],
        "edited": False, "created_at": now.isoformat(),
        "ai": {"model": s.llm_model_smart, "free_tier": s.gemini_data_policy != "all"},
    }
    _index(db, doc, label, transcription, extra)
    w, h = image_size(data, mime)
    db.add(NoteImage(document_id=doc.id, mime=mime, width=w, height=h, data=data))
    db.flush()
    log.info("note created doc=%s lecture=%s blocks=%d", doc.id, lecture_id, len(transcription.blocks))
    return doc


def _short(dt: datetime) -> str:
    from api.dates import to_ist

    d = to_ist(dt)
    return f"{d:%a} {d.day} {d:%b}"


def get_note(db: Session, note_id: int) -> Document:
    doc = db.get(Document, note_id)
    if doc is None or doc.source_type != SOURCE:
        raise HTTPException(status_code=404, detail="Note not found")
    return doc


def update_blocks(db: Session, note_id: int, transcription: Transcription) -> Document:
    doc = get_note(db, note_id)
    extra = dict(doc.extra or {})
    extra["blocks"] = transcription.model_dump(mode="json", by_alias=True)["blocks"]
    extra["edited"] = True
    _index(db, doc, str(extra.get("label") or doc.title), transcription, extra)
    db.flush()
    return doc


def note_image(db: Session, note_id: int) -> NoteImage:
    get_note(db, note_id)
    img = db.scalars(select(NoteImage).where(NoteImage.document_id == note_id)).first()
    if img is None:
        raise HTTPException(status_code=404, detail="Image not found")
    return img
