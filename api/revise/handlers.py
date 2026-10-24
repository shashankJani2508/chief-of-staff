"""Command handlers for REVISE & PREP: "revise term 1 FSA", "prep me for the interview with Acme".

Never guess silently: an ambiguous course shows chips, a missing course shows term/course chips, and a
missing company shows calendar-suggested chips (which he must tap) or one line "Which company and role?".
Importing this module also registers the pre-build job and the dev-fixture catalogue hook.
"""

from __future__ import annotations

import logging

import api.dev.fixtures_revise  # noqa: F401  (registers the dev catalogue hook)
from api.handlers import HandlerRequest, handler
from api.revise import packs  # registers the revise_prebuild job
from api.revise.catalogue import active_courses, match_course, rebuild_from_tags
from api.schemas import Chip, ChipsResult, CommandResultOut, MessageResult

log = logging.getLogger("cos.revise")


def _course_chip(c: object) -> Chip:
    term, name = getattr(c, "term"), getattr(c, "name")  # noqa: B009
    return Chip(label=f"{term} · {name}", command=f"/revise {term} {name}")


@handler("revise")
def revise(req: HandlerRequest) -> CommandResultOut:
    db = req.db
    rebuild_from_tags(db)  # lazy: tags may have changed since the last sync
    ent = req.entities or {}
    text = " ".join(str(v) for v in (ent.get("term"), ent.get("course") or ent.get("query")) if v)
    if not text:
        text = req.text
    m = match_course(db, text)
    if m.course is not None:
        result = packs.build_course_pack(db, m.course.id)
        db.commit()
        return result
    if m.candidates:
        return ChipsResult(text="Which course?", chips=[_course_chip(c) for c in m.candidates[:8]])
    in_term = active_courses(db, m.term) if m.term else []
    if in_term:
        return ChipsResult(text="Which course?", chips=[_course_chip(c) for c in in_term[:12]])
    terms = sorted({c.term for c in active_courses(db)})
    if not terms:
        return MessageResult(text="No courses yet. Tag documents with a course in Find, or add one in Settings.")
    if len(terms) == 1:
        return ChipsResult(text="Which course?", chips=[_course_chip(c) for c in active_courses(db, terms[0])[:12]])
    return ChipsResult(text="Which course?", chips=[Chip(label=t, command=f"/revise {t}") for t in terms])


@handler("interview_prep")
def interview_prep(req: HandlerRequest) -> CommandResultOut:
    from api.revise.interview import build_interview_pack, calendar_suggestions, parse_company_role

    db = req.db
    company, role = parse_company_role(req.text)
    rest = req.text.strip()[5:].strip() if req.text.strip().lower().startswith("/prep") else ""
    if company is None and rest and "interview" not in rest.lower():
        company = rest  # "/prep Acme": the slash form names the company directly
    if company:
        result = build_interview_pack(db, company, role or "")
        db.commit()
        return result
    suggestions = calendar_suggestions(db)
    if suggestions:
        return ChipsResult(
            text="Interview on your calendar. Which company?",
            chips=[Chip(label=c, command=f"/prep {c} |") for c in suggestions[:5]],
        )
    return MessageResult(text="Which company and role?")
