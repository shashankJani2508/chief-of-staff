"""Google Keep connector (scope keep.readonly), only if MESA's Workspace admin allows it.

API facts verified in the bundled keep.v1 discovery doc: notes.list(pageSize, pageToken, filter);
default filter returns non-trashed notes; Note has name, title, body{text|list}, createTime,
updateTime, trashed. Docs: https://developers.google.com/workspace/keep/api/reference/rest/v1/notes/list
The Keep API is for Google Workspace accounts and needs the admin to allow it (UNVERIFIED for MESA).

Read-only: only notes.list is called. Each run lists every live note (personal scale), re-indexes
those updated since the last success, and hides notes that disappeared (deleted/trashed).
On 403/permission errors the adapter raises SourceUnavailable("Not available on this account");
sync.py stores that as sources.status_note and the rest of the app carries on.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from api.parsing import ParsedPassage
from api.sources.base import DocumentRef, get_source_row

SOURCE_TYPE = "keep"
NUM_RETRIES = 4
UNAVAILABLE = "Not available on this account"


class SourceUnavailable(RuntimeError):
    """The account cannot use this source (not a failure to retry loudly). Message is content-free."""


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def note_text(note: dict[str, Any]) -> str:
    body = note.get("body") or {}
    if (body.get("text") or {}).get("text"):
        return str(body["text"]["text"])
    lines: list[str] = []

    def walk(items: list[dict[str, Any]], depth: int) -> None:
        for it in items:
            mark = "[x]" if it.get("checked") else "[ ]"
            lines.append("  " * depth + f"{mark} {(it.get('text') or {}).get('text', '')}")
            walk(it.get("childListItems") or [], depth + 1)

    walk((body.get("list") or {}).get("listItems") or [], 0)
    return "\n".join(lines)


def _service(db: Session) -> Any:
    from api.google_client import google_service

    return google_service(db, "keep", "v1")


class KeepAdapter:
    source_type = SOURCE_TYPE

    def __init__(self, service: Any | None = None) -> None:
        self._svc = service
        self._notes: dict[str, dict[str, Any]] = {}

    def svc(self, db: Session) -> Any:
        if self._svc is None:
            self._svc = _service(db)
        return self._svc

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
        notes: list[dict[str, Any]] = []
        token: str | None = None
        try:
            while True:
                resp = self.svc(db).notes().list(pageSize=100, pageToken=token).execute(num_retries=NUM_RETRIES)
                notes.extend(resp.get("notes", []))
                token = resp.get("nextPageToken")
                if not token:
                    break
        except Exception as exc:
            if getattr(getattr(exc, "resp", None), "status", None) in (401, 403):
                raise SourceUnavailable(UNAVAILABLE) from None
            raise
        row = get_source_row(db, SOURCE_TYPE)
        known = set((row.cursor or {}).get("known") or [])
        live: set[str] = set()
        refs: list[DocumentRef] = []
        for n in notes:
            nid = n.get("name") or ""
            if not nid or n.get("trashed"):
                continue
            live.add(nid)
            updated = _parse_time(n.get("updateTime"))
            if nid in known and since is not None and updated is not None and updated <= since:
                continue
            self._notes[nid] = n
            refs.append(DocumentRef(SOURCE_TYPE, nid, n.get("title") or "Untitled note", updated,
                                    link="https://keep.google.com/", path="Google Keep",
                                    mime="text/plain"))
        refs.extend(DocumentRef(SOURCE_TYPE, nid, nid, None, deleted=True) for nid in sorted(known - live))
        row.cursor = {"known": sorted(live)}
        return refs

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
        from api.parsing.extract import note_passages

        note = self._notes.get(ref.source_id) or {}
        when = ref.modified_at or _parse_time(note.get("createTime"))
        try:
            from api.dates import fmt_date

            date_text = fmt_date(when) if when else ""
        except ImportError:
            date_text = when.strftime("%d %b %Y") if when else ""
        text = note_text(note) or ref.title
        return list(note_passages(ref.title, date_text, text))
