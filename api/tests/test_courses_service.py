"""Course cards, lectures, material placement, summaries and the user endpoints."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from api.courses import service
from api.models import Document, Passage
from api.tests.courses_helpers import ist, make_course, make_doc, make_session

NOW = ist("2026-10-29 12:00")


def seeded(db: Session) -> tuple[Any, list[Any]]:
    c = make_course(db, starts_on=None)
    sess = [make_session(db, c, "2026-10-26 10:00"), make_session(db, c, "2026-10-27 10:00", cancelled=True),
            make_session(db, c, "2026-10-28 10:00"), make_session(db, c, "2026-11-02 10:00")]
    return c, sess


def test_numbering_status_and_card_counts(db: Session) -> None:
    c, s = seeded(db)
    make_doc(db, "material:1", "Deck", c, when="2026-10-26 09:00", topic="Decks")
    d = service.course_detail(db, c.id, NOW)
    assert d is not None
    assert [(lec.number, lec.status) for lec in d.lectures] == [
        (1, "past"), (None, "cancelled"), (2, "past"), (3, "upcoming")]
    card = d.course
    assert (card.lectures, card.upcoming, card.materials, card.summaries) == (3, 1, 1, 0)
    assert card.next_lecture is not None and card.next_lecture.label == "Mon 2 Nov · 10:00 AM"
    assert d.lectures[2].label == "Wed 28 Oct · 10:00–11:30 AM"
    out = service.list_courses(db, NOW)
    assert out.terms[0].term == "Term 2" and out.terms[0].courses[0].lectures == 3 and out.unsorted.count == 0


def test_material_placement_rules(db: Session) -> None:
    c, s = seeded(db)
    early = make_doc(db, "material:early", "Early reading", c, when="2026-10-20 09:00", topic="Pre-Reads")
    pre = make_doc(db, "material:pre", "Pre read two", c, when="2026-10-27 18:00", topic="Pre-Reads")
    post = make_doc(db, "material:post", "After class", c, when="2026-10-28 15:00", topic="Post Reads")
    deck = make_doc(db, "material:deck", "Notes.pptx", c, when="2026-10-28 15:00", topic="Misc", doc_type="slides")
    byname = make_doc(db, "material:l1", "Case-L1.pdf", c, when="2026-11-02 09:00", topic="Resources")
    titled = make_doc(db, "material:t", "Post-read: cash", c, when="2026-10-28 16:00", topic="Misc")
    outline = make_doc(db, "material:o", "Course outline", c, when="2026-10-20 09:00", topic="Outlines")
    undated = make_doc(db, "material:u", "Quiz codes", c, topic="Resources")
    fileL3 = make_doc(db, "material:f", "Reading", c, when="2026-10-20 09:00", topic="Resources")
    db.add(Passage(document_id=fileL3.id, location="x", text="Reading. File: week-L3.pdf.", position=0))
    rec = make_doc(db, "recording:r1", "Session 2", c, when="2026-10-28 13:00", topic="Class Recordings",
                   link="https://youtu.be/x")
    db.flush()
    d = service.course_detail(db, c.id, NOW)
    assert d is not None
    by_id = {lec.number: lec for lec in d.lectures if lec.number}

    def titles(n: int) -> dict[str, list[str]]:
        return {g.title: [i.title for i in g.items] for g in by_id[n].groups}

    t1, t2, t3 = titles(1), titles(2), titles(3)
    assert t1["Pre-reads"] == ["Early reading", "Pre read two"]  # before lecture 1 + published before lecture 2's day
    assert t1["Resources"] == ["Case-L1.pdf"]  # `-L1` beats the date rule
    assert t2["Post-reads"] == ["After class", "Post-read: cash"] and t2["Slides"] == ["Notes.pptx"]
    assert t3["Resources"] == ["Reading"]  # `-L3` in the stored file name
    assert [x.title for x in by_id[2].groups] == ["Slides", "Post-reads"]  # fixed order
    assert by_id[2].recording is not None and by_id[2].recording.url == "https://youtu.be/x"
    wide = {g.title: [i.title for i in g.items] for g in d.course_wide}
    assert wide == {"Course outline": ["Course outline"], "Resources": ["Quiz codes"]}
    assert early.id and pre.id and post.id and deck.id and byname.id and titled.id and outline.id
    assert undated.id and rec.id


def test_summary_attach_and_unsorted(auth_client: Any, db: Session) -> None:
    c, s = seeded(db)
    doc = Document(source_type="circleback", source_id="m1", title="AI with Mihirr Sose", tags_locked=True,
                   doc_type="meeting_notes", extra={"started_at": "2026-10-28T04:31:00+00:00", "duration_s": 5280,
                   "notes_md": "## Summary", "session_id": None, "url": "https://circleback.ai/meetings/m1",
                   "action_items": [{"title": "Do", "description": None, "assignee": "S", "status": "PENDING"}],
                   "attendees": [{"name": "A", "email": None}]})
    db.add(doc)
    db.commit()
    un = auth_client.get("/api/courses/unsorted").json()
    assert un["summaries"][0]["duration_min"] == 88 and un["summaries"][0]["label"] == "Wed 28 Oct · 10:01 AM"
    assert un["picker"][0]["lectures"][1] == {"id": s[2].id, "label": "Wed 28 Oct · 10:00 AM", "number": 2}
    assert auth_client.get("/api/courses").json()["unsorted"]["count"] == 1
    r = auth_client.post(f"/api/courses/lectures/{s[2].id}/summary", json={"document_id": doc.id})
    assert r.status_code == 200 and r.json()["summary"]["document_id"] == doc.id
    again = auth_client.post(f"/api/courses/lectures/{s[2].id}/summary", json={"document_id": doc.id})
    assert again.status_code == 200  # idempotent
    detail = auth_client.get(f"/api/courses/{c.id}").json()
    assert detail["course"]["summaries"] == 1 and set(detail) == {"course", "lectures", "course_wide"}
    assert auth_client.get("/api/courses/unsorted").json()["summaries"] == []
    db.expire_all()
    assert (db.get(Document, doc.id).course, db.get(Document, doc.id).tags_locked) == (c.name, True)  # type: ignore[union-attr]
    assert auth_client.post(f"/api/courses/lectures/{s[2].id}/summary", json={"document_id": 9999}).status_code == 404


def test_user_endpoints_need_sign_in(client: Any) -> None:
    for method, url in (("get", "/api/courses"), ("get", "/api/courses/1"), ("get", "/api/courses/unsorted"),
                        ("get", "/api/courses/notes/1/image")):
        assert getattr(client, method)(url).status_code in (401, 403)
    assert client.post("/api/courses/lectures/1/summary", json={"document_id": 1}).status_code in (401, 403)
    assert client.post("/api/courses/lectures/1/notes", json={}).status_code in (401, 403)
    assert client.patch("/api/courses/notes/1", json={"blocks": []}).status_code in (401, 403)
