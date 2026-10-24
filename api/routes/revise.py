"""HTTP routes: REVISE & PREP (catalogue, course packs, interview packs, pack hide/unhide, courses).

Everything here changes only this app's own tables; nothing is ever written to a source.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.deps import DB, User
from api.models.revise import Course
from api.revise import catalogue as cat
from api.revise import packs
from api.schemas import PackResult

log = logging.getLogger("cos.revise")
router = APIRouter()


class InterviewIn(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(default="", max_length=120)


class CourseIn(BaseModel):
    term: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=160)


class CoursePatch(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    add_alias: str | None = Field(default=None, max_length=60)
    merge_into_id: int | None = None


def _course_out(c: Course) -> dict[str, Any]:
    return {"id": c.id, "term": c.term, "name": c.name, "aliases": list(c.aliases or []), "source": c.source,
            "merged_into_id": c.merged_into_id}


def _get_course(db: Session, course_id: int) -> Course:
    c = db.get(Course, course_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return c


@router.get("/api/revise/catalogue")
def get_catalogue(user: User, db: DB) -> dict[str, Any]:
    out = cat.catalogue(db)
    db.commit()
    return out


@router.get("/api/revise/packs/course/{course_id}")
def course_pack(course_id: int, user: User, db: DB) -> PackResult:
    try:
        result = packs.build_course_pack(db, course_id)
    except packs.PackNotFound:
        raise HTTPException(status_code=404, detail="Course not found") from None
    db.commit()
    return result


@router.post("/api/revise/packs/interview")
def interview_pack(body: InterviewIn, user: User, db: DB) -> PackResult:
    from api.revise.interview import build_interview_pack

    result = build_interview_pack(db, body.company, body.role)
    db.commit()
    return result


@router.post("/api/revise/packs/{pack_key}/hide/{document_id}")
def hide_in_pack(pack_key: str, document_id: int, user: User, db: DB) -> dict[str, bool]:
    try:
        packs.hide(db, pack_key, document_id)
    except packs.PackNotFound:
        raise HTTPException(status_code=404, detail="Document not found") from None
    db.commit()
    log.info("pack hide doc=%s", document_id)
    return {"ok": True}


@router.post("/api/revise/packs/{pack_key}/unhide/{document_id}")
def unhide_in_pack(pack_key: str, document_id: int, user: User, db: DB) -> dict[str, bool]:
    packs.unhide(db, pack_key, document_id)
    db.commit()
    log.info("pack unhide doc=%s", document_id)
    return {"ok": True}


@router.get("/api/revise/courses")
def list_courses(user: User, db: DB) -> list[dict[str, Any]]:
    cat.rebuild_from_tags(db)
    db.commit()
    return [_course_out(c) for c in db.query(Course).order_by(Course.term, Course.name)]


@router.post("/api/revise/courses")
def add_course(body: CourseIn, user: User, db: DB) -> dict[str, Any]:
    c = cat.add_manual(db, body.term, body.name)
    db.commit()
    return _course_out(c)


@router.patch("/api/revise/courses/{course_id}")
def patch_course(course_id: int, body: CoursePatch, user: User, db: DB) -> dict[str, Any]:
    c = _get_course(db, course_id)
    if body.name:
        cat.rename(db, c, body.name)
    if body.add_alias:
        cat.add_alias(db, c, body.add_alias)
    if body.merge_into_id is not None:
        try:
            cat.merge(db, c, _get_course(db, body.merge_into_id))
        except ValueError:
            raise HTTPException(status_code=400, detail="Cannot merge a course into itself") from None
    db.commit()
    return _course_out(c)
