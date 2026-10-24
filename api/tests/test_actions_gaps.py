"""Actions gaps: draft recipient from the thread's reply_to/from (incl. the fixture email), compose
URL carries it; "block 2 hours tomorrow" picks the first free slot (or 10:00 without Google)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.actions import drafts
from api.actions.schedule import first_free_slot, propose
from api.dev.fixtures_find import seed
from api.models import Document
from api.remind.clock import ist_at, to_ist

DRAFT = {"subject": "Re: Updated CV attached", "body": "Dear team,\n\nI will upload it by [date]."}


def _to(url: str | None) -> list[str]:
    assert url
    return parse_qs(urlsplit(url).query)["to"]


def test_fixture_email_draft_fills_to_from_reply_to(db: Session, fake_llm: Any) -> None:
    seed(db)
    db.commit()
    doc = db.scalars(select(Document).where(Document.source_id == "email_cv")).one()
    fake_llm.push(DRAFT)
    res: Any = drafts.draft_reply(db, f"/draft doc_{doc.id} saying I'll upload it Friday", {})
    assert res.type == "draft" and res.to == "placement.desk@example.com"
    assert _to(res.gmail_compose_url) == ["placement.desk@example.com"]


def test_draft_falls_back_to_from_when_no_reply_to(db: Session, fake_llm: Any) -> None:
    doc = Document(source_type="fixture", source_id="m", title="FSA", doc_type="email",
                   extra={"from": "Prof Rao <rao@example.edu>", "reply_to": ""})
    db.add(doc)
    db.flush()
    fake_llm.push(DRAFT)
    res: Any = drafts.draft_reply(db, f"/draft doc_{doc.id} saying yes", {})
    assert res.to == "rao@example.edu" and _to(res.gmail_compose_url) == ["rao@example.edu"]


# ---- free slot ----------------------------------------------------------------------------------

NOW = datetime(2026, 10, 24, 6, 0, tzinfo=UTC)  # Sat 24 Oct, 11:30 AM IST
TOMORROW = to_ist(NOW).date() + timedelta(days=1)


def _ev(h1: int, m1: int, h2: int, m2: int) -> dict[str, Any]:
    return {"summary": "Busy", "start": {"dateTime": ist_at(TOMORROW, h1, m1).isoformat()},
            "end": {"dateTime": ist_at(TOMORROW, h2, m2).isoformat()}}


class Cal:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items
        self.calls: list[dict[str, Any]] = []
        self.inserts = 0

    def events(self) -> Cal:
        return self

    def list(self, **kw: Any) -> Cal:
        self.calls.append(kw)
        return self

    def insert(self, **kw: Any) -> Cal:  # pragma: no cover - proposing must never insert
        self.inserts += 1
        return self

    def execute(self) -> dict[str, Any]:
        return {"items": self.items}


def test_first_free_slot_pure() -> None:
    lo, hi = ist_at(TOMORROW, 9), ist_at(TOMORROW, 21)
    busy = [(ist_at(TOMORROW, 9), ist_at(TOMORROW, 10)), (ist_at(TOMORROW, 11), ist_at(TOMORROW, 13))]
    assert first_free_slot(busy, lo, hi, timedelta(hours=1)) == ist_at(TOMORROW, 10)
    assert first_free_slot(busy, lo, hi, timedelta(hours=2)) == ist_at(TOMORROW, 13)
    assert first_free_slot([(lo, hi)], lo, hi, timedelta(hours=1)) is None


def test_block_two_hours_tomorrow_uses_first_free_slot(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    cal = Cal([_ev(9, 0, 10, 30), _ev(11, 0, 12, 0), {"summary": "Holiday", "start": {"date": "x"},
                                                       "end": {"date": "y"}}])
    monkeypatch.setattr("api.google_client.google_service", lambda db, api, version: cal)
    res: Any = propose(db, "block 2 hours tomorrow", {"datetime_text": "2 hours tomorrow"}, now=NOW)
    assert res.type == "proposal"
    assert res.item.title.endswith("12:00 PM–2:00 PM"), res.item.title
    assert "first free slot between 9 AM and 9 PM" in (res.item.description.note or "")
    assert cal.inserts == 0
    assert cal.calls[0]["timeMin"] == ist_at(TOMORROW, 9).isoformat()


def test_block_tomorrow_without_google_proposes_10am(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from api.google_client import GoogleNotConnected

    def boom(*a: Any) -> Any:
        raise GoogleNotConnected("x")

    monkeypatch.setattr("api.google_client.google_service", boom)
    res: Any = propose(db, "block 2 hours tomorrow", {"datetime_text": "2 hours tomorrow"}, now=NOW)
    assert res.type == "proposal" and res.item.title.endswith("10:00 AM–12:00 PM"), res.item.title
    assert "Google isn't connected, so I proposed 10:00 AM" in (res.item.description.note or "")
