"""api/find/sync.py: isolation, flags, unreadable-by-name, deletes, BM25 rebuild (no network)."""

from __future__ import annotations

from datetime import UTC, datetime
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
    assert row.stats == {"listed": 3, "indexed": 1, "skipped": 0, "deleted": 1, "unreadable": 1, "partial": 0}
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


def test_out_of_time_keeps_progress_marker_and_resumes(
    db: Session, calls: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run that runs out of time must not move the watermark/cursor, or the rest would be lost."""
    monkeypatch.setattr(get_settings(), "sync_time_budget_s", -1.0)  # deadline already passed
    row = get_source_row(db, "gmail")
    row.cursor = {"history_id": "old", "since": "2026-07-27"}
    db.flush()
    refs = [DocumentRef("gmail", "m1", "Email"), DocumentRef("gmail", "m2", "Email")]
    assert sync.sync_source(db, "gmail", FakeAdapter("gmail", refs)) is True
    row = get_source_row(db, "gmail")
    assert calls["upsert"] == [] and calls["rebuild"] == []
    assert row.stats and row.stats["partial"] == 1 and row.stats["remaining"] == 2
    assert row.last_success_at is None  # not advanced
    assert row.cursor == {"history_id": "old", "since": "2026-07-27"}  # restored, not the new one


def test_resumed_run_skips_documents_already_stored(db: Session, calls: dict[str, list[Any]]) -> None:
    from api.models import Document

    db.add(Document(source_type="gmail", source_id="m1", title="stored"))
    db.add(Document(source_type="drive", source_id="f1", title="old", modified_at=datetime(2026, 10, 1, tzinfo=UTC)))
    db.flush()
    assert sync.sync_source(db, "gmail", FakeAdapter("gmail", [DocumentRef("gmail", "m1", "Email"),
                                                                 DocumentRef("gmail", "m2", "Email")])) is True
    assert calls["upsert"] == [("m2", True)]
    assert get_source_row(db, "gmail").stats["skipped"] == 1  # type: ignore[index]
    drive_refs = [DocumentRef("drive", "f1", "a.pdf", modified_at=datetime(2026, 10, 1, tzinfo=UTC)),
                  DocumentRef("drive", "f1", "a.pdf", modified_at=datetime(2026, 10, 5, tzinfo=UTC))]
    calls["upsert"].clear()
    assert sync.sync_source(db, "drive", FakeAdapter("drive", drive_refs)) is True
    assert calls["upsert"] == [("f1", True)]  # the unchanged listing is skipped, the newer one is re-indexed


def test_cron_runs_unfinished_sync_immediately(db: Session) -> None:
    from api import cron

    for t in ("gmail", "drive", "keep"):
        get_source_row(db, t).enabled = True
    get_source_row(db, "gmail").stats = {"partial": 1, "remaining": 40}
    get_source_row(db, "drive").stats = {"partial": 0}
    get_source_row(db, "keep").stats = {"partial": 1}
    get_source_row(db, "keep").enabled = False  # a switched-off source never counts
    db.commit()
    assert cron._unfinished_sync_jobs() == {"sync_gmail"}


def test_vanished_item_is_skipped_not_a_failed_run(db: Session, calls: dict[str, list[Any]]) -> None:
    """An email deleted between listing and fetching (Gmail 404) must not fail the whole sync."""
    from api.sources.base import ItemGone

    class Adapter(FakeAdapter):
        def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
            if ref.source_id == "gone":
                raise ItemGone(ref.source_id)
            return super().fetch_passages(db, ref)

    refs = [DocumentRef("gmail", "ok", "Email"), DocumentRef("gmail", "gone", "Email"),
            DocumentRef("gmail", "ok2", "Email")]
    assert sync.sync_source(db, "gmail", Adapter("gmail", refs)) is True
    assert [u[0] for u in calls["upsert"]] == ["ok", "ok2"] and calls["deleted"] == ["gone"]
    row = get_source_row(db, "gmail")
    assert row.consecutive_failures == 0 and row.stats and row.stats["deleted"] == 1
