"""HTTP routes: the Courses tab, Circleback webhook (public, signature-checked) and handwritten notes.

Everything here changes only this app's own tables; nothing is ever written to a source.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from api.config import get_settings
from api.courses import circleback, notes, service
from api.courses.blocks import Transcription
from api.courses.schemas import AttachIn, CourseDetail, CoursesOut, HandNote, Lecture, NoteIn, NotePatch, UnsortedOut
from api.db import session_scope
from api.deps import DB, User

log = logging.getLogger("cos.courses")
router = APIRouter()


@router.get("/api/courses")
def list_courses(user: User, db: DB) -> CoursesOut:
    return service.list_courses(db)


@router.get("/api/courses/unsorted")
def unsorted(user: User, db: DB) -> UnsortedOut:
    return service.unsorted(db)


@router.get("/api/courses/notes/{note_id}/image")
def note_image(note_id: int, user: User, db: DB) -> Response:
    img = notes.note_image(db, note_id)
    return Response(content=img.data, media_type=img.mime,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.patch("/api/courses/notes/{note_id}")
def patch_note(note_id: int, body: NotePatch, user: User, db: DB) -> HandNote:
    doc = notes.update_blocks(db, note_id, Transcription(blocks=body.blocks))
    db.commit()
    return service.hand_note_of(doc)


@router.post("/api/courses/lectures/{lecture_id}/notes")
def create_note(lecture_id: int, body: NoteIn, user: User, db: DB) -> HandNote:
    doc = notes.create_note(db, lecture_id, body.image_b64, body.mime, body.ai_consent, body.label)
    db.commit()
    return service.hand_note_of(doc)


@router.post("/api/courses/lectures/{lecture_id}/summary")
def attach_summary(lecture_id: int, body: AttachIn, user: User, db: DB) -> Lecture:
    lecture = service.attach_summary(db, lecture_id, body.document_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture or Circleback meeting not found")
    db.commit()
    return lecture


@router.get("/api/courses/{course_id}")
def course_detail(course_id: int, user: User, db: DB) -> CourseDetail:
    detail = service.course_detail(db, course_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return detail


def _ingest(payload: dict[str, Any]) -> bool:
    with session_scope() as db:
        return circleback.ingest(db, payload)


@router.post("/api/hooks/circleback")
async def circleback_hook(request: Request) -> dict[str, bool]:
    """Public (no session): authenticated only by the HMAC signature over the raw body."""
    secret = get_settings().circleback_webhook_secret
    if not secret:
        raise HTTPException(status_code=503, detail="Circleback webhook is not configured")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > circleback.MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Body too large")
    raw = await request.body()
    if len(raw) > circleback.MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Body too large")
    if not circleback.signature_ok(raw, request.headers.get("x-signature"), secret):
        raise HTTPException(status_code=401, detail="Bad signature")
    payload = circleback.parse_body(raw)
    if payload is None:
        raise HTTPException(status_code=400, detail="Unreadable meeting payload")
    matched = await run_in_threadpool(_ingest, payload)
    return {"ok": True, "matched": matched}

