"""api/find/sync.py: isolation, flags, unreadable-by-name, deletes, BM25 rebuild (no network)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from api.config import get_settings
from api.find import sync
from api.parsing import ParsedPassage, ParseError
from api.sources.base import DocumentRef, get_source_row
from api.sources.keep import UNAVAILABLE, SourceUnavailable


class FakeAdapter:
    def __init__(self, source_type: str, refs: list[DocumentRef] | None = None, fail: bool = False,
                 unavailable: bool = False) -> None:
        self.source_type = source_type
        self.refs, self.fail, self.unavailable = refs or [], fail, unavailable

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
        if self.unavailable:
            raise SourceUnavailable(UNAVAILABLE)
        if self.fail:
            raise ConnectionError("boom")
        return self.refs

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
        if ref.source_id == "bad":
            raise ParseError("broken file")
        return [ParsedPassage("p. 1", f"text of {ref.source_id}", 0)]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    import api.find.bm25 as bm25
    import api.find.index as index

    rec: dict[str, list[Any]] = {"upsert": [], "deleted": [], "rebuild": []}
    monkeypatch.setattr(index, "upsert_document",
                        lambda db, ref, passages, *, personal: rec["upsert"].append((ref.source_id, personal)))
    monkeypatch.setattr(index, "mark_deleted", lambda db, t, sid: rec["deleted"].append(sid))
    def fake_rebuild(db: Session) -> dict[str, int]:
        rec["rebuild"].append(1)
        return {}

    monkeypatch.setattr(bm25, "rebuild", fake_rebuild)
    for t in ("drive", "gmail", "keep", "granola"):
        monkeypatch.setattr(get_settings(), f"source_{t}_enabled", True)
    monkeypatch.setattr(get_settings(), "google_keep_enabled", True)
    return rec


def test_flags_off_nothing_runs(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "source_drive_enabled", False)
    ad = FakeAdapter("drive", fail=True)
    assert sync.sync_source(db, "drive", ad) is False
    assert get_source_row(db, "drive").last_sync_at is None
    monkeypatch.setattr(get_settings(), "source_keep_enabled", True)
    monkeypatch.setattr(get_settings(), "google_keep_enabled", False)
    assert sync.sync_source(db, "keep", FakeAdapter("keep", fail=True)) is False
    assert sync.sync_source(db, "laptop") is False  # laptop is pushed by the helper, never here


def test_flow_indexes_deletes_and_records_unreadable_name(db: Session, calls: dict[str, list[Any]]) -> None:
    refs = [DocumentRef("drive", "ok", "Ratios.xlsx"), DocumentRef("drive", "bad", "Broken.pdf"),
            DocumentRef("drive", "gone", "Old.pdf", deleted=True)]
    assert sync.sync_source(db, "drive", FakeAdapter("drive", refs)) is True
    assert calls["upsert"] == [("ok", True)] and calls["deleted"] == ["gone"] and calls["rebuild"] == [1]
    row = get_source_row(db, "drive")
    assert row.consecutive_failures == 0 and row.last_success_at is not None
    assert row.stats == {"listed": 3, "indexed": 1, "deleted": 1, "unreadable": 1}
    assert [u["name"] for u in row.unreadable or []] == ["Broken.pdf"]
    assert "broken file" not in str(row.unreadable)  # reason is the error type, never content


def test_failing_source_does_not_stop_another(db: Session, calls: dict[str, list[Any]]) -> None:
    assert sync.sync_source(db, "gmail", FakeAdapter("gmail", fail=True)) is False
    assert sync.sync_source(db, "gmail", FakeAdapter("gmail", fail=True)) is False
    assert sync.sync_source(db, "drive", FakeAdapter("drive", [DocumentRef("drive", "ok", "A")])) is True
    g = get_source_row(db, "gmail")
    assert g.consecutive_failures == 2 and g.last_error == "ConnectionError: sync failed"
    assert get_source_row(db, "drive").consecutive_failures == 0 and calls["upsert"] == [("ok", True)]


def test_failed_run_rolls_back_cursor(db: Session, calls: dict[str, list[Any]]) -> None:
    class CursorThenFail(FakeAdapter):
        def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
            get_source_row(db, "drive").cursor = {"known": ["x"]}
            raise TimeoutError("slow")

    assert sync.sync_source(db, "drive", CursorThenFail("drive")) is False
    assert get_source_row(db, "drive").cursor is None


def test_keep_unavailable_sets_status_note(db: Session, calls: dict[str, list[Any]]) -> None:
    assert sync.sync_source(db, "keep", FakeAdapter("keep", unavailable=True)) is False
    row = get_source_row(db, "keep")
    assert row.status_note == UNAVAILABLE and row.consecutive_failures == 0
    assert sync.sync_source(db, "keep", FakeAdapter("keep")) is True
    assert get_source_row(db, "keep").status_note is None


def test_jobs_registered() -> None:
    from api.scheduler import REGISTRY

    assert REGISTRY["sync_drive"].minutes == get_settings().sync_interval_min
    assert REGISTRY["sync_gmail"].minutes == get_settings().sync_interval_min
    assert REGISTRY["sync_granola"].minutes == get_settings().slow_sync_interval_min
    assert REGISTRY["sync_keep"].minutes == get_settings().slow_sync_interval_min
