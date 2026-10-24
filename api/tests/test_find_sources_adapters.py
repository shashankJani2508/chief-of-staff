"""Drive / Gmail / Keep / Granola adapters against fake service objects (no network)."""

from __future__ import annotations

import base64
import json
from typing import Any

import httplib2
import httpx
import pytest
from googleapiclient.errors import HttpError
from sqlalchemy.orm import Session

from api.config import get_settings
from api.parsing import ParsedPassage, UnsupportedFile
from api.sources import drive as drive_mod
from api.sources import gmail as gmail_mod
from api.sources.base import DocumentRef, get_source_row
from api.sources.drive import DOCX, PPTX, XLSX, DriveAdapter, export_choice
from api.sources.gmail import (
    GmailAdapter,
    attachment_parts,
    extract_body,
    gmail_link,
    html_to_text,
    strip_quoted,
)
from api.sources.granola import GranolaAdapter, note_sections
from api.sources.keep import UNAVAILABLE, KeepAdapter, SourceUnavailable, note_text


class Req:
    def __init__(self, result: Any = None, exc: Exception | None = None) -> None:
        self.result, self.exc = result, exc

    def execute(self, num_retries: int = 0) -> Any:
        if self.exc:
            raise self.exc
        return self.result


def http_error(status: int, reason: str = "x") -> HttpError:
    body = json.dumps({"error": {"code": status, "message": "m", "errors": [{"reason": reason}]}}).encode()
    return HttpError(httplib2.Response({"status": status}), body)


# ---- Drive ---------------------------------------------------------------------------------------


class FakeFiles:
    def __init__(self, tree: dict[str, list[dict[str, Any]]], media: dict[str, Any]) -> None:
        self.tree, self.media = tree, media
        self.exports: list[tuple[str, str]] = []

    def list(self, q: str, **_: Any) -> Req:
        if q == "sharedWithMe = true":
            return Req({"files": self.tree.get("shared", [])})
        folder = q.split("'")[1]
        return Req({"files": self.tree.get(folder, [])})

    def get(self, fileId: str, **_: Any) -> Req:  # noqa: N803 (Google's parameter name)
        return Req({"id": fileId, "name": "MBA"})

    def export_media(self, fileId: str, mimeType: str) -> Req:  # noqa: N803
        self.exports.append((fileId, mimeType))
        m = self.media[fileId]
        return Req(exc=m) if isinstance(m, Exception) else Req(m)

    def get_media(self, fileId: str, **_: Any) -> Req:  # noqa: N803
        return Req(self.media[fileId])


class FakeDrive:
    def __init__(self, files: FakeFiles) -> None:
        self._files = files

    def files(self) -> FakeFiles:
        return self._files


@pytest.fixture
def drive_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "drive_folder_ids", "root1")
    monkeypatch.setattr(get_settings(), "drive_include_shared", False)
    monkeypatch.setattr(DriveAdapter, "_download", lambda self, req: req.execute())


def _f(fid: str, name: str, mime: str, modified: str = "2026-10-01T10:00:00Z", **kw: Any) -> dict[str, Any]:
    return {"id": fid, "name": name, "mimeType": mime, "modifiedTime": modified,
            "webViewLink": f"https://drive.google.com/file/d/{fid}/view", **kw}


def test_export_choice_per_mime() -> None:
    assert export_choice("application/vnd.google-apps.document") == (DOCX, ".docx")
    assert export_choice("application/vnd.google-apps.spreadsheet") == (XLSX, ".xlsx")
    assert export_choice("application/vnd.google-apps.presentation") == (PPTX, ".pptx")
    assert export_choice("application/pdf") is None


def test_drive_walk_paths_cursor_and_removal(db: Session, drive_on: None) -> None:
    tree = {
        "root1": [_f("sub", "Finance", drive_mod.FOLDER_MIME), _f("a", "Notes.txt", "text/plain")],
        "sub": [_f("b", "Ratios", "application/vnd.google-apps.spreadsheet"),
                _f("img", "photo.png", "image/png")],
    }
    ad = DriveAdapter(FakeDrive(FakeFiles(tree, {})))
    refs = ad.list_changed(db, None)
    by_id = {r.source_id: r for r in refs}
    assert set(by_id) == {"a", "b"}  # unsupported image skipped, folders not documents
    assert by_id["b"].path == "Google Drive › MBA › Finance › Ratios"
    assert by_id["a"].link == "https://drive.google.com/file/d/a/view"
    cur = get_source_row(db, "drive").cursor
    assert cur is not None and cur["known"] == ["a", "b"] and cur["modified_after"].startswith("2026-10-01")

    # unchanged -> nothing; trashed -> deleted; vanished -> deleted
    tree["root1"] = [_f("sub", "Finance", drive_mod.FOLDER_MIME), _f("a", "Notes.txt", "text/plain", trashed=True)]
    tree["sub"] = []
    refs = DriveAdapter(FakeDrive(FakeFiles(tree, {}))).list_changed(db, None)
    assert sorted((r.source_id, r.deleted) for r in refs) == [("a", True), ("b", True)]


def test_drive_folder_list_set_skips_owned_listing(db: Session, drive_on: None) -> None:
    # With folders chosen, only those folders are walked (the empty-list "owned files" mode is
    # covered in test_find_gaps.py).
    files = FakeFiles({"root1": [_f("a", "x.txt", "text/plain")]}, {})
    assert [r.source_id for r in DriveAdapter(FakeDrive(files)).list_changed(db, None)] == ["a"]


def test_drive_export_and_download(db: Session, drive_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str | None]] = []

    def fake_extract(data: bytes, filename: str, mime: str | None = None) -> list[ParsedPassage]:
        calls.append((filename, mime))
        return [ParsedPassage("p. 1", data.decode(), 0)]

    monkeypatch.setattr(drive_mod, "extract_passages", fake_extract)
    files = FakeFiles({}, {"d": b"doc", "u": b"pdf"})
    ad = DriveAdapter(FakeDrive(files))
    ad.fetch_passages(db, DocumentRef("drive", "d", "Case brief", mime="application/vnd.google-apps.document"))
    assert files.exports == [("d", DOCX)]
    ad.fetch_passages(db, DocumentRef("drive", "u", "CV.pdf", mime="application/pdf"))
    assert calls == [("Case brief.docx", DOCX), ("CV.pdf", "application/pdf")]


def test_drive_export_too_large_is_unreadable(db: Session, drive_on: None) -> None:
    files = FakeFiles({}, {"big": http_error(403, "exportSizeLimitExceeded"), "huge": b"x" * (10 * 1024 * 1024 + 1)})
    ad = DriveAdapter(FakeDrive(files))
    for fid in ("big", "huge"):
        with pytest.raises(UnsupportedFile, match="too large to export"):
            ad.fetch_passages(db, DocumentRef("drive", fid, "Deck", mime="application/vnd.google-apps.presentation"))


# ---- Gmail ---------------------------------------------------------------------------------------


def _b(s: str | bytes) -> str:
    return base64.urlsafe_b64encode(s if isinstance(s, bytes) else s.encode()).decode().rstrip("=")


def test_gmail_body_plain_preferred() -> None:
    payload = {"mimeType": "multipart/alternative", "parts": [
        {"mimeType": "text/plain", "body": {"data": _b("Hello team\nSee you")}},
        {"mimeType": "text/html", "body": {"data": _b("<p>Hello HTML</p>")}},
    ]}
    assert extract_body(payload) == "Hello team\nSee you"


def test_gmail_body_html_only() -> None:
    html = "<html><head><style>p{}</style></head><body><p>Case &amp; brief</p><div>Due Fri</div>" \
           "<script>x()</script></body></html>"
    payload = {"mimeType": "text/html", "body": {"data": _b(html)}}
    assert extract_body(payload) == "Case & brief\n\nDue Fri" or extract_body(payload) == "Case & brief\nDue Fri"
    assert "x()" not in html_to_text(html)


def test_gmail_strip_quoted_reply() -> None:
    text = "Sounds good.\n\nOn Mon, 12 Oct 2026 at 9:14 PM Prof X <x@y.z> wrote:\n> old line\n> more"
    assert strip_quoted(text) == "Sounds good."
    # "wrote:" not followed by a quote is kept (conservative)
    assert "wrote:" in strip_quoted("He said:\nOn Monday Ravi wrote: a poem\nnice")


def test_gmail_attachment_size_cap() -> None:
    payload = {"parts": [
        {"filename": "small.pdf", "mimeType": "application/pdf", "body": {"attachmentId": "a1", "size": 1000}},
        {"filename": "big.pdf", "mimeType": "application/pdf",
         "body": {"attachmentId": "a2", "size": 21 * 1024 * 1024}},
        {"filename": "pic.png", "mimeType": "image/png", "body": {"attachmentId": "a3", "size": 10}},
    ]}
    keep, too_big = attachment_parts(payload, 20)
    assert [p["filename"] for p in keep] == ["small.pdf"] and too_big == ["big.pdf"]


def test_gmail_link_builder() -> None:
    assert gmail_link("18abc") == "https://mail.google.com/mail/u/0/#all/18abc"


class FakeGmail:
    def __init__(self, history_exc: Exception | None = None) -> None:
        self.history_exc = history_exc
        self.list_q: list[str] = []
        self.message = {
            "id": "m1", "threadId": "t1", "internalDate": "1792300000000",
            "payload": {"headers": [{"name": "Subject", "value": "Case brief"},
                                    {"name": "From", "value": "Prof Rao <rao@x.test>"},
                                    {"name": "To", "value": "me@x.test"}],
                        "mimeType": "multipart/mixed",
                        "parts": [{"mimeType": "text/plain", "body": {"data": _b("Read the case.")}},
                                  {"filename": "case.txt.pdf", "mimeType": "application/pdf",
                                   "body": {"attachmentId": "att", "size": 10}}]},
        }

    def users(self) -> FakeGmail:
        return self

    def messages(self) -> FakeGmail:
        return self

    def attachments(self) -> FakeGmail:
        return self

    def history(self) -> Any:
        outer = self

        class H:
            def list(self, **kw: Any) -> Req:
                if outer.history_exc:
                    return Req(exc=outer.history_exc)
                return Req({"historyId": "200", "history": [
                    {"messagesAdded": [{"message": {"id": "m2", "labelIds": ["INBOX"]}},
                                       {"message": {"id": "d1", "labelIds": ["DRAFT"]}}]},
                    {"messagesDeleted": [{"message": {"id": "m1"}}]}]})

        return H()

    def getProfile(self, userId: str) -> Req:  # noqa: N802,N803
        return Req({"historyId": "100"})

    def list(self, userId: str, q: str, **_: Any) -> Req:  # noqa: N803
        self.list_q.append(q)
        return Req({"messages": [{"id": "m1"}]})

    def get(self, userId: str, id: str, **_: Any) -> Req:  # noqa: A002,N803
        if id == "att":
            return Req({"data": _b(b"%PDF")})
        return Req(self.message)


def test_gmail_full_then_history(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "gmail_since", "2026-07-01")
    svc = FakeGmail()
    refs = GmailAdapter(svc).list_changed(db, None)
    assert [r.source_id for r in refs] == ["m1"] and svc.list_q == ["after:2026/07/01"]
    assert get_source_row(db, "gmail").cursor == {"history_id": "100", "since": "2026-07-01"}
    refs = GmailAdapter(svc).list_changed(db, None)
    assert [(r.source_id, r.deleted) for r in refs] == [("m1", True), ("m2", False)]  # draft skipped
    assert get_source_row(db, "gmail").cursor == {"history_id": "200", "since": "2026-07-01"}


def test_gmail_history_404_falls_back_to_full(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "gmail_since", "2026-07-01")
    get_source_row(db, "gmail").cursor = {"history_id": "5", "since": "2026-07-01"}
    svc = FakeGmail(history_exc=http_error(404))
    assert [r.source_id for r in GmailAdapter(svc).list_changed(db, None)] == ["m1"]
    assert get_source_row(db, "gmail").cursor == {"history_id": "100", "since": "2026-07-01"}


def test_gmail_empty_since_uses_default_window(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "gmail_since", "")
    svc = FakeGmail()
    assert [r.source_id for r in GmailAdapter(svc).list_changed(db, None)] == ["m1"]
    assert svc.list_q and svc.list_q[0].startswith("after:")


def test_gmail_fetch_fills_metadata_and_attachment(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import api.parsing.extract as extract

    monkeypatch.setattr(extract, "email_passages",
                        lambda s, f, d, b: [ParsedPassage(f'Email "{s}" · {f} · {d}', b, 0)])
    monkeypatch.setattr(gmail_mod, "extract_passages",
                        lambda data, name, mime=None: [ParsedPassage("p. 1", "attachment text", 0)])
    ref = DocumentRef("gmail", "m1", "Email")
    passages = GmailAdapter(FakeGmail()).fetch_passages(db, ref)
    assert ref.title == "Case brief" and ref.link == gmail_link("t1")
    assert ref.extra["from"] == "Prof Rao <rao@x.test>" and ref.extra["thread_id"] == "t1"
    assert passages[0].location.startswith('Email "Case brief" · Prof Rao · ')
    assert passages[0].text == "Read the case."
    assert passages[1].location == 'Attachment "case.txt.pdf" › p. 1' and passages[1].position == 1


# ---- Keep ----------------------------------------------------------------------------------------


class FakeKeep:
    def __init__(self, result: Any = None, exc: Exception | None = None) -> None:
        self.r = Req(result, exc)

    def notes(self) -> FakeKeep:
        return self

    def list(self, **_: Any) -> Req:
        return self.r


def test_keep_403_is_unavailable(db: Session) -> None:
    with pytest.raises(SourceUnavailable, match=UNAVAILABLE):
        KeepAdapter(FakeKeep(exc=http_error(403, "forbidden"))).list_changed(db, None)


def test_keep_lists_notes_and_text(db: Session) -> None:
    notes = {"notes": [
        {"name": "notes/1", "title": "Ideas", "updateTime": "2026-10-01T00:00:00Z",
         "body": {"text": {"text": "Pitch deck"}}},
        {"name": "notes/2", "title": "Old", "trashed": True},
    ]}
    refs = KeepAdapter(FakeKeep(notes)).list_changed(db, None)
    assert [r.source_id for r in refs] == ["notes/1"]
    lst = {"body": {"list": {"listItems": [{"text": {"text": "a"}, "checked": True,
                                            "childListItems": [{"text": {"text": "b"}}]}]}}}
    assert note_text(lst) == "[x] a\n  [ ] b"


# ---- Granola -------------------------------------------------------------------------------------


def test_granola_lists_with_cursor_and_retries_429() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx.Response(429)
        if "cursor=c2" in str(request.url):
            return httpx.Response(200, json={"notes": [{"id": "not_2", "title": "B"}], "hasMore": False})
        return httpx.Response(200, json={"notes": [{"id": "not_1", "title": "A"}], "hasMore": True, "cursor": "c2"})

    client = httpx.Client(base_url="https://public-api.granola.ai/v1", transport=httpx.MockTransport(handler))
    refs = GranolaAdapter(client, sleep=lambda s: None).list_changed(None, None)  # type: ignore[arg-type]
    assert [r.source_id for r in refs] == ["not_1", "not_2"] and len(calls) == 3


def test_granola_sections() -> None:
    note = {"summary": "Key points", "transcript": [{"speaker": {"source": "microphone"}, "text": "hi"}]}
    assert note_sections(note) == [("Summary", "Key points"), ("Transcript", "microphone: hi")]
