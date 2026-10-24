"""FIND gaps: recency among near-tied results, CVs newest first, email row actions, sender headers,
description backfill after the data policy becomes "all", Gmail/Drive default scopes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.dev.fixtures_find import seed
from api.find import bm25
from api.find.index import backfill_descriptions, document_to_item, upsert_document
from api.find.search import cv_newest_first, prefer_recent_near_ties, search_documents
from api.find.types import ScoredDocument
from api.models import Document
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef, get_source_row
from api.sources.drive import FOLDER_MIME, DriveAdapter
from api.sources.gmail import GmailAdapter, effective_since
from api.tests.test_find_sources_adapters import FakeGmail


@pytest.fixture(autouse=True)
def _fresh_bm25() -> Iterator[None]:
    bm25.invalidate()
    yield
    bm25.invalidate()


def _sd(i: int, score: float, month: int, doc_type: str | None = None) -> ScoredDocument:
    return ScoredDocument(i, f"d{i}", "fixture", doc_type, datetime(2026, month, 1, tzinfo=UTC), score)


# ---- 1. ranking ---------------------------------------------------------------------------------


def test_near_ties_prefer_most_recent() -> None:
    ranked = [_sd(1, 1.0, 1), _sd(2, 0.98, 9), _sd(3, 0.5, 12)]
    assert [s.document_id for s in prefer_recent_near_ties(ranked)] == [2, 1, 3]  # 3 is not a tie


def test_cv_slots_newest_first() -> None:
    ranked = [_sd(1, 1.0, 1, "cv"), _sd(2, 0.9, 5, "email"), _sd(3, 0.5, 10, "cv")]
    assert [s.document_id for s in cv_newest_first(ranked)] == [3, 2, 1]


@pytest.mark.parametrize("query", ["my CV", "CV", "where is my CV"])
def test_my_cv_returns_v3_before_v2(db: Session, fake_llm: Any, query: str) -> None:
    seed(db)
    db.commit()
    titles = [h.title for h in search_documents(db, query)]
    assert titles.index("Shashank_CV_v3.pdf (fixture)") < titles.index("Shashank_CV_v2.pdf (fixture)")


def test_doc_type_cv_filter_newest_first(db: Session, fake_llm: Any) -> None:
    seed(db)
    db.commit()
    hits = search_documents(db, "MBA candidate business analyst", filters={"doc_type": "cv"})
    assert [h.title for h in hits] == ["Shashank_CV_v3.pdf (fixture)", "Shashank_CV_v2.pdf (fixture)"]


# ---- 2/3. email headers + row actions -----------------------------------------------------------


def _fixture_email(db: Session) -> Document:
    seed(db)
    db.commit()
    return db.scalars(select(Document).where(Document.source_id == "email_cv")).one()


def test_fixture_email_has_sender_and_row_actions(db: Session, fake_llm: Any) -> None:
    doc = _fixture_email(db)
    assert doc.extra and doc.extra["from"].endswith("<placement.cell@example.com>")
    assert doc.extra["to"] and doc.extra["reply_to"].endswith("<placement.desk@example.com>")
    acts = document_to_item(doc).description.actions
    assert [a.label for a in acts] == ["Draft reply"]  # fixture email has no link
    assert acts[0].command == f"/draft doc_{doc.id} "


def test_gmail_row_has_open_in_gmail_action(db: Session) -> None:
    doc = Document(source_type="gmail", source_id="m1", title="Hi", doc_type="email",
                   link="https://mail.google.com/mail/u/0/#all/t1")
    file_doc = Document(source_type="drive", source_id="f1", title="Deck", doc_type="slides")
    db.add_all([doc, file_doc])
    db.flush()
    acts = document_to_item(doc).description.actions
    assert [(a.label, a.command, a.href) for a in acts] == [
        ("Draft reply", f"/draft doc_{doc.id} ", None), ("Open in Gmail", None, doc.link)]
    assert document_to_item(file_doc).description.actions == []


def test_gmail_fetch_stores_reply_to(db: Session) -> None:
    svc = FakeGmail()
    payload: Any = svc.message["payload"]
    payload["headers"].append({"name": "Reply-To", "value": "Desk <desk@x.test>"})
    ref = DocumentRef("gmail", "m1", "Email")
    GmailAdapter(svc).fetch_passages(db, ref)
    assert ref.extra["from"] == "Prof Rao <rao@x.test>"
    assert ref.extra["to"] == "me@x.test" and ref.extra["reply_to"] == "Desk <desk@x.test>"


# ---- 4. description backfill --------------------------------------------------------------------


def _real_doc(db: Session, sid: str, *, locked: bool = False) -> Document:
    ref = DocumentRef("drive", sid, f"{sid}.pdf", datetime(2026, 10, 1, tzinfo=UTC))
    doc = upsert_document(db, ref, [ParsedPassage("p. 1", "Session notes on working capital.", 0)], personal=True)
    if locked:
        doc.tags_locked, doc.doc_type, doc.course = True, "other", "Mine"
    db.flush()
    return doc


DESC = {"description": "Notes on working capital.", "doc_type": "session_notes", "course": "FSA"}


def test_backfill_describes_after_policy_all(db: Session, fake_llm: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    free = _real_doc(db, "a")
    locked = _real_doc(db, "b", locked=True)
    assert free.ai_description is None and fake_llm.calls == []  # blocked under fixtures_only
    assert backfill_descriptions(db) == 0 and fake_llm.calls == []
    monkeypatch.setattr(get_settings(), "gemini_data_policy", "all")
    fake_llm.push(DESC, DESC)
    assert backfill_descriptions(db) == 2
    assert [c["personal"] for c in fake_llm.calls] == [True, True]
    assert free.ai_description == "Notes on working capital." and free.course == "FSA"
    assert free.described_hash == free.content_hash
    assert locked.ai_description and locked.course == "Mine" and locked.doc_type == "other"  # tags_locked wins
    assert backfill_descriptions(db) == 0  # nothing left


# ---- 7. default scopes --------------------------------------------------------------------------


def test_gmail_since_defaults_to_90_days_and_sticks(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    assert effective_since("", {}, today=date(2026, 10, 24)) == ("2026-07-26", True)
    assert effective_since(" 2026-01-01 ", {"since": "x", "since_default": True}) == ("2026-01-01", False)
    monkeypatch.setattr(get_settings(), "gmail_since", "")
    svc = FakeGmail()
    assert [r.source_id for r in GmailAdapter(svc).list_changed(db, None)] == ["m1"]
    cur = get_source_row(db, "gmail").cursor
    assert cur is not None and cur["since_default"] is True
    assert svc.list_q == ["after:" + cur["since"].replace("-", "/")]
    GmailAdapter(svc).list_changed(db, None)  # second run: incremental, no new full listing
    assert len(svc.list_q) == 1


class _Req:
    def __init__(self, v: Any) -> None:
        self.v = v

    def execute(self, **_: Any) -> Any:
        return self.v


class OwnedDrive:
    def __init__(self) -> None:
        self.qs: list[str] = []

    def about(self) -> OwnedDrive:
        return self

    def files(self) -> OwnedDrive:
        return self

    def get(self, **kw: Any) -> _Req:
        assert kw == {"fields": "user(emailAddress)"}
        return _Req({"user": {"emailAddress": "shashank@example.com"}})

    def list(self, q: str, **_: Any) -> _Req:
        self.qs.append(q)
        if q == "sharedWithMe = true":
            return _Req({"files": [{"id": "s", "name": "Shared.pdf", "mimeType": "application/pdf"}]})
        return _Req({"files": [{"id": "o", "name": "Mine.pdf", "mimeType": "application/pdf",
                                "modifiedTime": "2026-10-01T10:00:00Z"}]})


@pytest.mark.parametrize("shared", [False, True])
def test_drive_empty_folders_syncs_owned_files(db: Session, monkeypatch: pytest.MonkeyPatch, shared: bool) -> None:
    monkeypatch.setattr(get_settings(), "drive_folder_ids", "")
    monkeypatch.setattr(get_settings(), "drive_include_shared", shared)
    svc = OwnedDrive()
    refs = DriveAdapter(svc).list_changed(db, None)
    assert svc.qs[0] == f"'shashank@example.com' in owners and trashed = false and mimeType != '{FOLDER_MIME}'"
    assert sorted(r.source_id for r in refs) == (["o", "s"] if shared else ["o"])
    assert next(r for r in refs if r.source_id == "o").path == "Google Drive › My Drive › Mine.pdf"
