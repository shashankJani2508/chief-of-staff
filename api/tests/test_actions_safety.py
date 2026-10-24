"""Actions safety: no Gmail send/draft-create anywhere, Gmail scope read-only, Calendar writes only
with a valid one-time token, Undo deletes only the stored event id."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session

from api.config import GOOGLE_SCOPES, REPO_ROOT, get_settings

FORBIDDEN = (
    "messages().send", "drafts().create", "/gmail/v1/users/me/messages/send",
    "gmail.send", "gmail.compose", "gmail.modify",
)
CALLS = FORBIDDEN[:3]  # actual send/draft-create calls: banned everywhere, tests included
SKIP_DIRS = {"node_modules", ".next", "__pycache__"}
TESTS_DIR = REPO_ROOT / "api" / "tests"


def _files() -> list[Path]:
    out: list[Path] = []
    for root in (REPO_ROOT / "api", REPO_ROOT / "web" / "src"):
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if p.is_file() and p.suffix in {".py", ".ts", ".tsx", ".js", ".mjs", ".json"} \
                    and not SKIP_DIRS & set(p.parts):
                out.append(p)
    return out


def test_no_gmail_send_or_draft_create_anywhere() -> None:
    me = Path(__file__).resolve()
    hits = []
    for p in _files():
        if p.resolve() == me:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        # Other tests may name banned scopes in negative assertions ("gmail.send" not in ...);
        # app code may not mention them at all.
        banned = CALLS if TESTS_DIR in p.resolve().parents else FORBIDDEN
        hits += [f"{p.relative_to(REPO_ROOT)}: {f}" for f in banned if f in text]
    assert hits == []


def test_gmail_scope_is_readonly_only() -> None:
    gmail = [s for s in get_settings().google_scopes() if "gmail" in s]
    assert gmail == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert [s for s in GOOGLE_SCOPES if "gmail" in s] == gmail


class FakeCal:
    def __init__(self) -> None:
        self.inserts: list[dict[str, Any]] = []
        self.deletes: list[dict[str, Any]] = []
        self.lists = 0

    def events(self) -> FakeCal:
        return self

    def list(self, **kw: Any) -> Any:
        self.lists += 1
        return _Exec({"items": [{"id": "other-1", "summary": "Strategy class"}]})

    def insert(self, **kw: Any) -> Any:
        self.inserts.append(kw)
        return _Exec({"id": f"new-{len(self.inserts)}"})

    def delete(self, **kw: Any) -> Any:
        self.deletes.append(kw)
        return _Exec({})


class _Exec:
    def __init__(self, v: dict[str, Any]) -> None:
        self.v = v

    def execute(self) -> dict[str, Any]:
        return self.v


@pytest.fixture
def cal(monkeypatch: pytest.MonkeyPatch) -> FakeCal:
    fake = FakeCal()
    monkeypatch.setattr("api.google_client.google_service", lambda db, api, version: fake)
    return fake


def _propose(db: Session, now: datetime | None = None) -> Any:
    from api.actions.schedule import propose

    res: Any = propose(db, "block Sat 10 to 12 for FSA revision", {"datetime_text": "Sat 10 to 12"}, now=now)
    db.commit()
    assert res.type == "proposal"
    return res


def test_proposal_surface_and_overlaps(db: Session, cal: FakeCal) -> None:
    res = _propose(db)
    assert res.item.title.startswith("FSA revision · ") and res.item.title.endswith("10:00 AM–12:00 PM")
    assert any(f.value == "Strategy class" for f in res.item.description.fields)
    assert cal.inserts == []  # proposing never writes


def test_missing_duration_proposes_one_hour(db: Session, cal: FakeCal) -> None:
    from api.actions.schedule import propose

    res: Any = propose(db, "block tomorrow 9am for FSA revision", {"datetime_text": "tomorrow 9am"})
    assert res.type == "proposal"
    assert "9:00 AM–10:00 AM" in res.item.title
    assert "1 hour" in (res.item.description.note or "")


def test_google_not_connected_note(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from api.actions.schedule import propose
    from api.google_client import GoogleNotConnected

    def boom(*a: Any) -> Any:
        raise GoogleNotConnected("x")

    monkeypatch.setattr("api.google_client.google_service", boom)
    res: Any = propose(db, "block Sat 10 to 12 for FSA revision", {"datetime_text": "Sat 10 to 12"})
    assert "Connect Google to check overlaps" in (res.item.description.note or "")


def test_confirm_requires_valid_one_time_token(auth_client: Any, db: Session, cal: FakeCal) -> None:
    res = _propose(db)
    url = f"/api/actions/proposals/{res.proposal_id}/confirm"
    assert auth_client.post(url, json={"token": "wrong-token"}).status_code == 400
    assert cal.inserts == []
    ok = auth_client.post(url, json={"token": res.confirm_token})
    assert ok.status_code == 200, ok.text
    assert ok.json()["text"].startswith("Added to Calendar · ")
    assert ok.json()["undo_seconds"] == 30
    # reused token: refused, still exactly one insert
    assert auth_client.post(url, json={"token": res.confirm_token}).status_code == 400
    assert len(cal.inserts) == 1
    body = cal.inserts[0]["body"]
    assert body["summary"] == "FSA revision" and body["start"]["timeZone"] == "Asia/Kolkata"


def test_expired_token_refused(auth_client: Any, db: Session, cal: FakeCal) -> None:
    res = _propose(db, now=datetime.now(UTC) - timedelta(minutes=20))
    r = auth_client.post(f"/api/actions/proposals/{res.proposal_id}/confirm", json={"token": res.confirm_token})
    assert r.status_code == 400
    assert cal.inserts == []


def test_token_of_another_proposal_refused(auth_client: Any, db: Session, cal: FakeCal) -> None:
    a, b = _propose(db), _propose(db)
    r = auth_client.post(f"/api/actions/proposals/{a.proposal_id}/confirm", json={"token": b.confirm_token})
    assert r.status_code == 400
    assert cal.inserts == []


def test_cancelled_proposal_cannot_confirm(auth_client: Any, db: Session, cal: FakeCal) -> None:
    res = _propose(db)
    assert auth_client.post(f"/api/actions/proposals/{res.proposal_id}/cancel").status_code == 200
    r = auth_client.post(f"/api/actions/proposals/{res.proposal_id}/confirm", json={"token": res.confirm_token})
    assert r.status_code == 400 and cal.inserts == []


def test_undo_deletes_only_stored_event(auth_client: Any, db: Session, cal: FakeCal) -> None:
    res = _propose(db)
    auth_client.post(f"/api/actions/proposals/{res.proposal_id}/confirm", json={"token": res.confirm_token})
    r = auth_client.post(f"/api/actions/proposals/{res.proposal_id}/undo")
    assert r.status_code == 200
    assert cal.deletes == [{"calendarId": "primary", "eventId": "new-1"}]
    # second undo refused, no further deletes
    assert auth_client.post(f"/api/actions/proposals/{res.proposal_id}/undo").status_code == 400
    assert len(cal.deletes) == 1


def test_undo_refused_after_window_and_without_confirm(db: Session, cal: FakeCal) -> None:
    from api.actions.schedule import ActionError, confirm, undo

    res = _propose(db)
    import uuid

    pid = uuid.UUID(res.proposal_id)
    with pytest.raises(ActionError):
        undo(db, pid)  # never confirmed
    confirm(db, pid, res.confirm_token)
    with pytest.raises(ActionError):
        undo(db, pid, now=datetime.now(UTC) + timedelta(seconds=31))
    assert cal.deletes == []


def test_command_box_schedule_then_confirm(auth_client: Any, db: Session, cal: FakeCal) -> None:
    out = auth_client.post("/api/command", json={"text": "/schedule Sat 10 to 12 for FSA revision"}).json()
    assert out["intent"] == "schedule" and out["result"]["type"] == "proposal"
    assert cal.inserts == []
    r = out["result"]
    ok = auth_client.post(f"/api/actions/proposals/{r['proposal_id']}/confirm", json={"token": r["confirm_token"]})
    assert ok.status_code == 200 and len(cal.inserts) == 1
