"""Handwritten notes: block schema, upload rules, consent, edit + reindex, image access."""

from __future__ import annotations

import base64
import struct
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from api.config import get_settings
from api.courses.blocks import Transcription
from api.llm import FakeLLM, PersonalDataBlocked, check_policy, upload_consent
from api.models import Document
from api.tests.courses_helpers import make_course, make_session

PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 640, 480) + b"\x08\x02\x00\x00\x00"
       + b"\x00" * 20)
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 40


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


PAGE = {"blocks": [
    {"type": "text", "text": "Unit economics", "style": "heading"},
    {"type": "bullet", "level": 1, "text": "CAC = spnd / custmrs"},
    {"type": "checkbox", "checked": True, "text": "email prof"},
    {"type": "text", "text": "pay back in [?] months"},
    {"type": "box", "children": [{"type": "text", "text": "LTV > 3x CAC"}]},
    {"type": "table", "rows": [["a", "b"], ["1", "2"]]},
    {"type": "tree", "root": {"text": "Growth", "children": [{"text": "Paid", "children": []}]}},
    {"type": "diagram", "nodes": [{"id": "n1", "text": "Lead", "boxed": True}, {"id": "n2", "text": "Sale"}],
     "edges": [{"from": "n1", "to": "n2", "label": None}]},
    {"type": "drawing", "note": "[drawing: a curve]"},
]}


@pytest.fixture
def lecture(db: Session) -> Any:
    c = make_course(db)
    s = make_session(db, c, "2026-10-28 10:00")
    db.commit()
    return s


def llm(fake_llm: Any) -> FakeLLM:
    assert isinstance(fake_llm, FakeLLM)
    return fake_llm


def upload(client: Any, lecture_id: int, data: bytes = PNG, mime: str = "image/png", consent: bool = True) -> Any:
    return client.post(f"/api/courses/lectures/{lecture_id}/notes",
                       json={"image_b64": b64(data), "mime": mime, "ai_consent": consent})


def test_block_schema_roundtrip_and_fidelity_guards() -> None:
    t = Transcription.model_validate(PAGE)
    assert t.blocks[3].uncertain is True  # type: ignore[union-attr]  # "[?]" is flagged by code
    assert t.blocks[0].uncertain is False  # type: ignore[union-attr]
    dumped = t.model_dump(mode="json", by_alias=True)
    assert dumped["blocks"][7]["edges"][0]["from"] == "n1"
    for bad in ({"type": "text", "text": "x", "summary": "extra"}, {"type": "poem", "text": "x"},
                {"type": "bullet", "level": 9, "text": "x"}, {"type": "text", "style": "bold", "text": "x"},
                {"type": "table", "rows": [["a"]], "caption": "c"}):
        with pytest.raises(ValidationError):
            Transcription.model_validate({"blocks": [bad]})
    with pytest.raises(ValidationError):
        Transcription.model_validate({"blocks": [], "title": "invented"})


def test_consent_required_then_allowed(auth_client: Any, fake_llm: Any, lecture: Any, db: Session) -> None:
    f = llm(fake_llm).push(PAGE)
    r = upload(auth_client, lecture.id, consent=False)
    assert r.status_code == 409 and r.json()["detail"] == "consent_required" and f.calls == []
    r = upload(auth_client, lecture.id, consent=True)
    assert r.status_code == 200
    body = r.json()
    assert body["ai"] == {"model": get_settings().llm_model_smart, "free_tier": True}
    assert body["edited"] is False and body["lecture_id"] == lecture.id
    assert body["label"].startswith("Notes · Wed 28 Oct")
    assert len(body["blocks"]) == 9 and body["image_url"] == f"/api/courses/notes/{body['id']}/image"
    assert f.calls[0]["images"] == 1 and f.calls[0]["tier"] == "smart" and "NEVER summarise" in f.calls[0]["system"]
    doc = db.get(Document, body["id"])
    assert doc is not None and (doc.source_type, doc.doc_type, doc.tags_locked) == ("notes", "personal_note", True)
    assert doc.course == "AI with Mihirr Sose" and doc.term == "Term 2"
    locs = [p.location for p in doc.passages]
    assert locs[0] == f'Notes "{doc.title}" › block 1' and len(locs) == 9
    assert any("Lead -> Sale" in p.text for p in doc.passages) and any("Growth" in p.text for p in doc.passages)
    detail = auth_client.get(f"/api/courses/{lecture.course_id}").json()
    assert [n["id"] for n in detail["lectures"][0]["my_notes"]] == [body["id"]]
    pack = auth_client.get(f"/api/revise/packs/course/{lecture.course_id}").json()
    assert "My notes" in [s["title"] for s in pack["sections"]]


def test_paid_policy_needs_no_consent(auth_client: Any, fake_llm: Any, lecture: Any,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_data_policy", "all")
    llm(fake_llm).push(PAGE)
    r = upload(auth_client, lecture.id, consent=False)
    assert r.status_code == 200 and r.json()["ai"]["free_tier"] is False


def test_upload_validation(auth_client: Any, fake_llm: Any, lecture: Any) -> None:
    f = llm(fake_llm)
    assert upload(auth_client, lecture.id, b"\x89PNG\r\n\x1a\n" + b"\x00" * 3_400_000).status_code == 413
    assert upload(auth_client, lecture.id, JPEG, "image/png").status_code == 415  # lying mime
    assert upload(auth_client, lecture.id, b"GIF89a....", "image/gif").status_code == 415
    assert upload(auth_client, lecture.id, b"<html>not an image</html>", "image/jpeg").status_code == 415
    bad = auth_client.post(f"/api/courses/lectures/{lecture.id}/notes",
                           json={"image_b64": "@@not base64@@", "mime": "image/png", "ai_consent": True})
    assert bad.status_code == 400
    extra = auth_client.post(f"/api/courses/lectures/{lecture.id}/notes",
                             json={"image_b64": b64(PNG), "mime": "image/png", "extra": 1})
    assert extra.status_code == 422
    assert upload(auth_client, 99999).status_code == 404
    assert f.calls == []  # nothing reached the model


def test_model_failure_is_502(auth_client: Any, fake_llm: Any, lecture: Any) -> None:
    llm(fake_llm).push({"blocks": [{"type": "text", "text": "x", "summary": "no"}]},
                       {"blocks": [{"type": "essay"}]})
    r = upload(auth_client, lecture.id)
    assert r.status_code == 502 and "could not transcribe" in r.json()["detail"]


def test_patch_edits_reindexes_and_flags_edited(auth_client: Any, fake_llm: Any, lecture: Any, db: Session) -> None:
    llm(fake_llm).push(PAGE)
    note = upload(auth_client, lecture.id).json()
    r = auth_client.patch(f"/api/courses/notes/{note['id']}",
                          json={"blocks": [{"type": "text", "text": "pay back in 6 months"}]})
    assert r.status_code == 200 and r.json()["edited"] is True
    assert r.json()["blocks"][0]["text"] == "pay back in 6 months"
    db.expire_all()
    doc = db.get(Document, note["id"])
    assert doc is not None and [p.text for p in doc.passages] == ["pay back in 6 months"]
    unknown = auth_client.patch(f"/api/courses/notes/{note['id']}",
                                json={"blocks": [{"type": "text", "text": "x", "bonus": 1}]})
    assert unknown.status_code == 422
    assert auth_client.patch(f"/api/courses/notes/{note['id']}", json={"blocks": [], "x": 1}).status_code == 422
    assert auth_client.patch("/api/courses/notes/99999", json={"blocks": []}).status_code == 404


def test_image_endpoint_is_private_and_encrypted_at_rest(auth_client: Any, fake_llm: Any, lecture: Any,
                                                         db: Session) -> None:
    llm(fake_llm).push(PAGE)
    note = upload(auth_client, lecture.id).json()
    r = auth_client.get(note["image_url"])
    assert r.status_code == 200 and r.content == PNG and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "private, no-store"
    raw = db.execute(text("SELECT data FROM note_images")).scalar_one()
    assert bytes(raw) != PNG and PNG[:12] not in bytes(raw)
    assert db.scalars(select(Document).where(Document.source_type == "notes")).one().id == note["id"]


def test_background_calls_stay_blocked_by_the_policy() -> None:
    with pytest.raises(PersonalDataBlocked):
        check_policy(True)  # a scheduler job: no per-upload consent
    with upload_consent(True):
        check_policy(True)  # only inside the explicit upload
    with pytest.raises(PersonalDataBlocked):
        check_policy(True)  # and it does not leak out of the request
    check_policy(False)
