"""Actions: reply drafts (placeholders, privacy gate, compose link) and the Tools tab (open_tool)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.orm import Session

from api.actions import drafts, tools
from api.models import Document, Draft, Passage

PLACEHOLDER_DRAFT = {
    "subject": "Re: FSA report",
    "body": "Dear Prof Rao,\n\nThank you for the reminder. I will submit the FSA report by [date].",
}


def _email(db: Session, source_type: str = "fixture") -> Document:
    doc = Document(source_type=source_type, source_id=f"{source_type}:mail1", title="FSA report",
                   doc_type="email", extra={"from": "Prof Rao <rao@example.edu>"})
    db.add(doc)
    db.flush()
    db.add(Passage(document_id=doc.id, location="Email body", text="Please send the FSA report.", position=0))
    db.flush()
    return doc


def test_draft_from_email_row_keeps_placeholders(db: Session, fake_llm: Any) -> None:
    doc = _email(db)
    fake_llm.push(PLACEHOLDER_DRAFT)
    res: Any = drafts.draft_reply(db, f"/draft doc_{doc.id} saying I'll submit it soon", {})
    assert res.type == "draft"
    assert "[date]" in res.body
    assert res.body.rstrip().endswith("Shashank")  # sign-off appended
    assert res.to == "rao@example.edu"
    call = fake_llm.calls[0]
    assert "[placeholder in brackets]" in call["system"]
    assert "Never invent dates, numbers, names, promises or attachments" in call["system"]
    assert call["personal"] is False and call["tier"] == "smart"
    assert "Please send the FSA report." in call["prompt"]
    saved = db.get(Draft, __import__("uuid").UUID(res.draft_id))
    assert saved is not None and saved.subject == "Re: FSA report"
    assert res.gmail_compose_url and res.gmail_compose_url.startswith("https://mail.google.com/mail/?view=cm")


def test_real_gmail_text_blocked_on_free_tier(db: Session, fake_llm: Any) -> None:
    doc = _email(db, "gmail")
    res: Any = drafts.draft_reply(db, f"/draft doc_{doc.id} saying yes", {})
    assert res.type == "message" and "paid-tier" in res.text
    assert fake_llm.calls == []


def test_pasted_email_drafts_without_personal_flag(db: Session, fake_llm: Any) -> None:
    fake_llm.push(PLACEHOLDER_DRAFT)
    paste = "reply saying I'll submit\n\nFrom: Prof Rao\nSubject: FSA report\n\nDear Shashank,\n" + "x " * 120
    res: Any = drafts.draft_reply(db, paste, {})
    assert res.type == "draft"
    assert fake_llm.calls[0]["personal"] is False


def test_describe_asks_this_email(db: Session, fake_llm: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from api.find.types import ScoredDocument

    docs = [ScoredDocument(document_id=i, title=f"Mail {i}", source_type="gmail", doc_type="email",
                           modified_at=None, score=1.0 / i) for i in (1, 2, 3)]
    seen: dict[str, Any] = {}

    def fake_search(db: Session, query: str, **kw: Any) -> list[ScoredDocument]:
        seen.update(kw, query=query)
        return docs

    monkeypatch.setattr("api.find.search.search_documents", fake_search)
    res: Any = drafts.draft_reply(db, "reply to Prof Rao saying I'll submit by Monday", {})
    assert res.type == "chips" and res.text.startswith("This email? Mail 1")
    assert res.chips[0].label == "Yes"
    assert res.chips[0].command == "/draft doc_1 I'll submit by Monday"
    assert len(res.chips) == 3  # Yes + 2 alternatives
    assert seen["filters"] == {"source_type": "gmail"} and seen["query"] == "Prof Rao"
    assert fake_llm.calls == []  # nothing drafted until he picks


def test_compose_url_too_long_falls_back_to_copy() -> None:
    assert drafts.compose_url("a@b.c", "Hi", "short") is not None
    assert drafts.compose_url("a@b.c", "Hi", "word " * 600) is None
    d = Draft(subject="Hi", body="word " * 600, to_addr=None)
    d.id = __import__("uuid").uuid4()
    res = drafts.draft_result(d)
    assert res.gmail_compose_url is None and res.note == "Too long for a link — use Copy"


def test_drafts_routes_list_and_dismiss(auth_client: Any, db: Session) -> None:
    d = Draft(subject="Re: FSA report", body="Body", to_addr=None)
    db.add(d)
    db.commit()
    rows = auth_client.get("/api/drafts").json()
    assert len(rows) == 1 and rows[0]["kind"] == "draft" and rows[0]["meta"] == "Today"
    assert auth_client.post(f"/api/drafts/{d.id}/dismiss").status_code == 200
    assert auth_client.get("/api/drafts").json() == []
    assert auth_client.post(f"/api/drafts/{d.id}/restore").status_code == 200
    assert auth_client.patch(f"/api/drafts/{d.id}", json={"subject": "New"}).json()["subject"] == "New"


def test_open_tool_name_and_alias(db: Session) -> None:
    from api.dev.fixtures_actions import seed

    assert seed(db) == 2 and seed(db) == 0  # idempotent
    res: Any = tools.open_tool(db, "open the cricket optimizer")
    assert res.type == "items"
    item = res.items[0]
    assert item.title == "Cricket optimizer (fixture)" and item.meta is None and item.fixture
    assert item.description.actions[0].href == "https://example.com/cricket"
    alias: Any = tools.open_tool(db, "team picker")
    assert alias.type == "items" and alias.items[0].title.startswith("Cricket")


def test_open_tool_ambiguous_gives_chips(db: Session) -> None:
    tools.create_tool(db, tools.ToolIn(name="Resume helper", url="https://example.com/a"))
    tools.create_tool(db, tools.ToolIn(name="Resume grader", url="https://example.com/b"))
    res: Any = tools.open_tool(db, "resume")
    assert res.type == "chips"
    assert {c.label for c in res.chips} == {"Resume helper", "Resume grader"}
    assert tools.open_tool(db, "zzzz qqq").type == "message"


def test_tools_crud_routes_and_url_validation(auth_client: Any, db: Session) -> None:
    bad = auth_client.post("/api/tools", json={"name": "X", "url": "javascript:alert(1)"})
    assert bad.status_code == 422
    a = auth_client.post("/api/tools", json={"name": "Alpha", "url": "https://example.com/a"}).json()
    b = auth_client.post("/api/tools", json={"name": "Beta", "url": "https://example.com/b"}).json()
    ids = [int(b["id"].split("_")[1]), int(a["id"].split("_")[1])]
    order = auth_client.post("/api/tools/reorder", json={"ids": ids}).json()
    assert [t["title"] for t in order] == ["Beta", "Alpha"]
    assert auth_client.patch(f"/api/tools/{ids[1]}", json={"name": "Alpha 2"}).json()["title"] == "Alpha 2"
    assert auth_client.delete(f"/api/tools/{ids[0]}").status_code == 200
    assert [t["title"] for t in auth_client.get("/api/tools").json()] == ["Alpha 2"]


def test_command_box_open_tool(auth_client: Any, db: Session) -> None:
    from api.dev.fixtures_actions import seed

    seed(db)
    db.commit()
    out = auth_client.post("/api/command", json={"text": "/tool cricket"}).json()
    assert out["intent"] == "open_tool"
    assert out["result"]["type"] == "items"
    assert out["result"]["items"][0]["description"]["actions"][0]["href"] == "https://example.com/cricket"
