"""Remind HTTP routes + dev fixtures (no live services)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dev.fixtures_remind import seed_remind_fixtures
from api.models import Item


def test_today_with_fixtures_and_task_routes(auth_client: Any, db: Session) -> None:
    seed_remind_fixtures(db)
    seed_remind_fixtures(db)  # idempotent
    db.commit()
    assert len(list(db.scalars(select(Item).where(Item.source_type == "fixture")))) == 6
    resp = auth_client.get("/api/today")
    assert resp.status_code == 200
    body = resp.json()
    keys = [s["key"] for s in body["sections"]]
    assert keys[0] == "overdue" and "today" in keys and "coming_up" in keys
    assert body["nexus"]["enabled"] is False
    for s in body["sections"]:
        for it in s["items"]:
            assert it["fixture"] is True and it["dismiss_url"]
    r = auth_client.post("/api/tasks", json={"title": "Email the placement cell", "due_text": "tomorrow 11am"})
    assert r.status_code == 200 and r.json()["text"].startswith("Added: Email the placement cell · ")
    task = db.scalars(select(Item).where(Item.source_type == "app")).one()
    assert auth_client.post(f"/api/tasks/{task.id}/complete").status_code == 200
    assert auth_client.get("/api/reminders/upcoming").status_code == 200
    sent = auth_client.post("/api/briefs/send-now")
    assert sent.status_code == 200
    assert auth_client.get("/api/briefs").json()[0]["kind"] == "brief"


def test_today_requires_login(client: Any) -> None:
    assert client.get("/api/today").status_code == 401
