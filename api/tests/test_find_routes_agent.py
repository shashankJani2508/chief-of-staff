"""FIND + agent routes: device tokens (revoked -> 401), ingest, search, dismiss/restore, tag lock."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.find import bm25
from api.models import DeviceToken, Document


@pytest.fixture(autouse=True)
def _fresh_bm25() -> Iterator[None]:
    bm25.invalidate()
    yield
    bm25.invalidate()


def payload(text: str = "Working capital notes for session four") -> dict[str, Any]:
    return {"documents": [{"source_id": "h1", "title": "Session4.docx", "path": r"C:\MBA\Session4.docx",
                           "mime": None, "modified_at": "2026-10-20T10:00:00Z", "content_hash": "x",
                           "passages": [{"location": "para 1", "text": text, "position": 0}]}],
            "deleted": [], "unreadable": [{"name": "scan.pdf", "reason": "no text layer (needs OCR)"}]}


def test_device_token_ingest_and_revoke(auth_client: Any, db: Session, fake_llm: Any) -> None:
    r = auth_client.post("/api/devices", json={"label": "Laptop"})
    assert r.status_code == 200
    token, dev_id = r.json()["token"], r.json()["id"]
    row = db.scalars(select(DeviceToken)).one()
    assert row.token_hash != token and len(row.token_hash) == 64  # only the hash is stored
    h = {"Authorization": f"Bearer {token}"}
    assert auth_client.get("/api/agent/ping", headers=h).status_code == 200
    r = auth_client.post("/api/agent/ingest", json=payload(), headers=h)
    assert r.status_code == 200 and r.json()["upserted"] == 1
    assert fake_llm.calls == []  # laptop text is personal: no LLM call on the free tier
    found = auth_client.get("/api/find", params={"q": "working capital"}).json()
    assert found["items"][0]["title"] == "Session4.docx"
    assert auth_client.get("/api/find/recent").json() == ["working capital"]
    assert auth_client.post(f"/api/devices/{dev_id}/revoke").status_code == 200
    assert auth_client.post("/api/agent/ingest", json=payload(), headers=h).status_code == 401
    assert auth_client.get("/api/agent/ping", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_ingest_requires_device_and_caps_passages(auth_client: Any, db: Session) -> None:
    assert auth_client.post("/api/agent/ingest", json=payload()).status_code == 401
    token = auth_client.post("/api/devices", json={"label": "L"}).json()["token"]
    big = payload()
    big["documents"][0]["passages"] = [{"location": f"para {i}", "text": "x", "position": i} for i in range(501)]
    r = auth_client.post("/api/agent/ingest", json=big, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 413


def test_dismiss_restore_and_tags(auth_client: Any, db: Session, fake_llm: Any) -> None:
    token = auth_client.post("/api/devices", json={"label": "L"}).json()["token"]
    auth_client.post("/api/agent/ingest", json=payload(), headers={"Authorization": f"Bearer {token}"})
    doc = db.scalars(select(Document)).one()
    assert auth_client.post(f"/api/documents/{doc.id}/dismiss").status_code == 200
    assert auth_client.get("/api/find", params={"q": "working capital"}).json()["items"] == []
    assert auth_client.post(f"/api/documents/{doc.id}/restore").status_code == 200
    assert len(auth_client.get("/api/find", params={"q": "working capital"}).json()["items"]) == 1
    tags = {"course": "Financial Statement Analysis", "term": "Term 1", "doc_type": "session_notes"}
    r = auth_client.patch(f"/api/documents/{doc.id}/tags", json=tags)
    assert r.status_code == 200
    db.expire_all()
    assert db.get(Document, doc.id).tags_locked is True  # type: ignore[union-attr]
    assert auth_client.patch(f"/api/documents/{doc.id}/tags", json={"doc_type": "bogus"}).status_code == 422


def test_find_requires_login(client: Any) -> None:
    assert client.get("/api/find", params={"q": "x"}).status_code == 401
