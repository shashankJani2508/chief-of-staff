"""Smoke tests for the shared core written before the features."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from api.config import GOOGLE_SCOPES, REFUSAL
from api.crypto import decrypt, encrypt
from api.deps import User
from api.models import Item


def test_health(client) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_encrypt_round_trip() -> None:
    token = encrypt("Case 4 submission")
    assert token != "Case 4 submission"
    assert decrypt(token) == "Case 4 submission"


def test_encrypted_columns_unreadable_in_raw_sql(db) -> None:
    db.add(Item(kind="task", source_type="app", source_id="t1", title="Secret title",
                payload={"note": "secret payload"}))
    db.commit()
    raw_title, raw_payload = db.execute(text("SELECT title, payload FROM items")).one()
    assert "Secret" not in raw_title and raw_title.startswith("gAAAAA")
    assert "secret" not in raw_payload
    loaded = db.query(Item).one()
    assert loaded.title == "Secret title" and loaded.payload == {"note": "secret payload"}


def test_scopes_are_narrow() -> None:
    banned = ("gmail.send", "gmail.compose", "gmail.modify", "auth/drive\"", "auth/drive ")
    joined = " ".join(GOOGLE_SCOPES) + " "
    assert "https://www.googleapis.com/auth/gmail.readonly" in GOOGLE_SCOPES
    assert not any(b in joined for b in banned)
    assert "https://www.googleapis.com/auth/drive " not in joined


def test_refusal_string_exact() -> None:
    assert REFUSAL == "Not found in the documents provided."


def test_unauthenticated_is_rejected(client) -> None:
    r = APIRouter()

    @r.get("/api/_probe")
    def probe(user: User) -> dict[str, str]:
        return {"user": user}

    client.app.include_router(r)
    assert client.get("/api/_probe").status_code == 401


def test_session_cookie_accepted(auth_client) -> None:
    r = APIRouter()

    @r.get("/api/_probe2")
    def probe(user: User) -> dict[str, str]:
        return {"user": user}

    auth_client.app.include_router(r)
    assert auth_client.get("/api/_probe2").json() == {"user": "shashank@example.test"}
