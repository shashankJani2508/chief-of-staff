"""Google Drive connector (scope drive.readonly). Read-only: only files.list / files.get / files.export
are ever called; nothing is written, moved or trashed in Drive.

Scope of sync (Q5): the folders in DRIVE_FOLDER_IDS, walked recursively, plus "Shared with me"
when DRIVE_INCLUDE_SHARED is true. Empty folder list -> every non-trashed file Shashank OWNS in My
Drive (files shared with him stay excluded unless DRIVE_INCLUDE_SHARED):
q = "'<his email>' in owners and trashed = false and mimeType != '<folder mime>'". Each term is a
documented example on https://developers.google.com/workspace/drive/api/guides/search-files
("'test@example.org' in owners", "trashed = false", "mimeType != 'application/vnd.google-apps.folder'").
His address comes from about.get(fields="user(emailAddress)") (drive.readonly is an allowed scope,
https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get) rather than the 'me'
alias, which those pages do not document. Owned files have no folder walk, so their path is
"Google Drive › My Drive".

Incremental strategy (decided): a metadata walk with files.list each run, comparing each file's
modifiedTime to the cursor and the seen-id set to the previous run's set.
Docs: https://developers.google.com/workspace/drive/api/guides/search-files (q terms
`'<id>' in parents`, `sharedWithMe = true`) and
https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list.
Why not changes.list (https://developers.google.com/workspace/drive/api/guides/manage-changes): it
reports changes for the whole drive, so we would still need folder ancestry to filter to Q5's
folders, and it cannot tell us a file was moved OUT of a chosen folder without the same walk.
The walk is metadata only (cheap at a student's scale) and detects removal exactly.

Cursor (sources.cursor, ids only, no content): {"modified_after": ISO8601, "known": [file ids]}.

Exports (verified in the bundled drive.v3 discovery doc: "the exported content is limited to 10 MB"):
Docs -> docx, Sheets -> xlsx, Slides -> pptx. Over the limit -> UnsupportedFile("too large to export"),
which sync.py lists under "Couldn't read".
"""

from __future__ import annotations

import io
import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from api.config import get_settings
from api.parsing import ParsedPassage, UnsupportedFile, extract_passages
from api.sources.base import DocumentRef, get_source_row

log = logging.getLogger("cos.sources.drive")

SOURCE_TYPE = "drive"
NUM_RETRIES = 4  # googleapiclient retries 429/5xx (and rate-limit 403s) with exponential backoff
EXPORT_LIMIT_BYTES = 10 * 1024 * 1024
FOLDER_MIME = "application/vnd.google-apps.folder"
FIELDS = "nextPageToken, files(id, name, mimeType, modifiedTime, trashed, webViewLink, size, parents)"

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
# Native Google file -> (export mime, extension). Export formats per
# https://developers.google.com/workspace/drive/api/guides/ref-export-formats
EXPORTS: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (DOCX, ".docx"),
    "application/vnd.google-apps.spreadsheet": (XLSX, ".xlsx"),
    "application/vnd.google-apps.presentation": (PPTX, ".pptx"),
}
UPLOADED = {
    "application/pdf": ".pdf",
    DOCX: ".docx",
    PPTX: ".pptx",
    XLSX: ".xlsx",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "text/csv": ".csv",
}
SUPPORTED_EXT = (".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md", ".csv")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def export_choice(mime: str) -> tuple[str, str] | None:
    """(export mime, extension) for a native Google file, else None."""
    return EXPORTS.get(mime)


def is_supported(name: str, mime: str) -> bool:
    return mime in EXPORTS or mime in UPLOADED or name.lower().endswith(SUPPORTED_EXT)


def _filename(name: str, mime: str) -> str:
    """A filename whose extension tells the parser the format."""
    if mime in EXPORTS:
        ext = EXPORTS[mime][1]
    else:
        ext = UPLOADED.get(mime, "")
    return name if not ext or name.lower().endswith(ext) else name + ext


def _service(db: Session) -> Any:
    from api.google_client import google_service

    return google_service(db, "drive", "v3")


class DriveAdapter:
    source_type = SOURCE_TYPE

    def __init__(self, service: Any | None = None) -> None:
        self._svc = service

    def svc(self, db: Session) -> Any:
        if self._svc is None:
            self._svc = _service(db)
        return self._svc

    # ---- listing -------------------------------------------------------------------------------

    def _list(self, db: Session, q: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        token: str | None = None
        while True:
            resp = (
                self.svc(db).files()
                .list(q=q, fields=FIELDS, pageSize=1000, pageToken=token, spaces="drive",
                      supportsAllDrives=True, includeItemsFromAllDrives=True)
                .execute(num_retries=NUM_RETRIES)
            )
            out.extend(resp.get("files", []))
            token = resp.get("nextPageToken")
            if not token:
                return out

    def _owned_query(self, db: Session) -> str:
        about = self.svc(db).about().get(fields="user(emailAddress)").execute(num_retries=NUM_RETRIES)
        # An address never legitimately contains a quote or backslash; drop them so q stays well-formed.
        email = str((about.get("user") or {}).get("emailAddress") or "").translate({ord("'"): None, ord("\\"): None})
        if not email:
            raise RuntimeError("Drive did not return the account email")
        return f"'{email}' in owners and trashed = false and mimeType != '{FOLDER_MIME}'"

    def _walk(self, db: Session, root_id: str) -> list[tuple[dict[str, Any], str]]:
        """All non-folder files under root (recursive) with their human folder path."""
        root = self.svc(db).files().get(fileId=root_id, fields="id, name", supportsAllDrives=True) \
            .execute(num_retries=NUM_RETRIES)
        found: list[tuple[dict[str, Any], str]] = []
        stack: list[tuple[str, str]] = [(root_id, f"Google Drive › {root.get('name', 'Folder')}")]
        seen: set[str] = set()
        while stack:
            folder_id, path = stack.pop()
            if folder_id in seen:  # Drive allows shortcuts/multi-parent loops; never walk twice
                continue
            seen.add(folder_id)
            for f in self._list(db, f"'{folder_id}' in parents"):
                if f.get("mimeType") == FOLDER_MIME:
                    if not f.get("trashed"):
                        stack.append((f["id"], f"{path} › {f.get('name', '')}"))
                else:
                    found.append((f, path))
        return found

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
        s = get_settings()
        folder_ids = [x.strip() for x in s.drive_folder_ids.split(",") if x.strip()]
        row = get_source_row(db, SOURCE_TYPE)
        cursor = dict(row.cursor or {})
        after = _parse_time(cursor.get("modified_after"))
        known: set[str] = set(cursor.get("known") or [])

        files: list[tuple[dict[str, Any], str]] = []
        for fid in folder_ids:
            files.extend(self._walk(db, fid))
        if not folder_ids:
            files.extend((f, "Google Drive › My Drive") for f in self._list(db, self._owned_query(db)))
        if s.drive_include_shared:
            files.extend((f, "Google Drive › Shared with me") for f in self._list(db, "sharedWithMe = true")
                         if f.get("mimeType") != FOLDER_MIME)

        refs: list[DocumentRef] = []
        live: set[str] = set()
        newest = after
        for f, folder_path in files:
            fid = f["id"]
            name = f.get("name", "Untitled")
            mime = f.get("mimeType", "")
            modified = _parse_time(f.get("modifiedTime"))
            if f.get("trashed"):
                if fid in known:
                    refs.append(DocumentRef(SOURCE_TYPE, fid, name, modified, deleted=True))
                continue
            if fid in live or not is_supported(name, mime):
                continue
            live.add(fid)
            if modified and (newest is None or modified > newest):
                newest = modified
            if fid in known and after is not None and modified is not None and modified <= after:
                continue
            refs.append(DocumentRef(
                SOURCE_TYPE, fid, name, modified, link=f.get("webViewLink"),
                path=f"{folder_path} › {name}", mime=mime,
                extra={"size": int(f["size"])} if f.get("size") else {},
            ))
        # Gone from every chosen folder (deleted forever, moved out, unshared) -> hide in app.
        already = {r.source_id for r in refs if r.deleted}
        refs.extend(DocumentRef(SOURCE_TYPE, fid, fid, None, deleted=True)
                    for fid in sorted(known - live - already))

        row.cursor = {"modified_after": newest.isoformat() if newest else None, "known": sorted(live)}
        return refs

    # ---- content -------------------------------------------------------------------------------

    def _download(self, request: Any) -> bytes:
        from googleapiclient.http import MediaIoBaseDownload

        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk(num_retries=NUM_RETRIES)
        return buf.getvalue()

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
        mime = ref.mime or ""
        files = self.svc(db).files()
        choice = export_choice(mime)
        if choice is not None:
            export_mime, _ = choice
            try:
                data = self._download(files.export_media(fileId=ref.source_id, mimeType=export_mime))
            except Exception as exc:
                # Drive answers 403 "exportSizeLimitExceeded" over 10 MB (reason string UNVERIFIED).
                if _is_export_too_large(exc):
                    raise UnsupportedFile("too large to export") from None
                raise
            if len(data) > EXPORT_LIMIT_BYTES:
                raise UnsupportedFile("too large to export")
            return extract_passages(data, _filename(ref.title, mime), export_mime)
        data = self._download(files.get_media(fileId=ref.source_id, supportsAllDrives=True))
        return extract_passages(data, _filename(ref.title, mime), mime or None)


def _is_export_too_large(exc: Exception) -> bool:
    status = getattr(getattr(exc, "resp", None), "status", None)
    reason = str(getattr(exc, "reason", "") or "") + str(getattr(exc, "error_details", "") or "")
    return status == 403 and "exportSizeLimitExceeded" in reason
