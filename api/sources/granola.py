"""Granola connector: the official Granola REST API (Business/Enterprise plans), read-only.

Facts from https://docs.granola.ai/introduction (checked 24 Oct 2026):
- Base URL https://public-api.granola.ai/v1, header `Authorization: Bearer grn_...`
  (key created in the desktop app: Settings → Connectors → API keys; Business plan members can create one).
- GET /v1/notes (filter `created_after`, pagination `cursor`; response `notes`, `hasMore`, `cursor`).
- GET /v1/notes/{id}?include=transcript -> `id`, `title`, `owner`, `summary`, `transcript[{speaker, text}]`.
- Only notes with an AI summary and transcript are returned. Rate limit 25 req / 5 s burst, 5 req/s
  sustained; over it -> 429 (we retry with backoff).
UNVERIFIED (not stated on that page, so handled defensively): the note date field name (we try
`created_at`, `createdAt`, `date`), the `created_after` value format (we send ISO 8601 UTC), whether
`summary` is plain text or markdown, and Basic/Pro plan access. Because only `created_after` exists,
edits to an already-synced note are not picked up (known gap).
Off by default (SOURCE_GRANOLA_ENABLED=false). With no key it raises SourceDisabled.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy.orm import Session

from api.config import get_settings
from api.parsing import ParsedPassage, UnsupportedFile
from api.sources.base import DocumentRef, SourceDisabled
from api.sources.keep import SourceUnavailable

SOURCE_TYPE = "granola"
BASE_URL = "https://public-api.granola.ai/v1"
MAX_TRIES = 5
NO_KEY = "Add a Granola API key (Business plan) to sync meeting notes"


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def note_date(note: dict[str, Any]) -> datetime | None:
    for key in ("created_at", "createdAt", "date"):  # UNVERIFIED field name
        dt = _parse_time(note.get(key))
        if dt:
            return dt
    return None


def note_sections(note: dict[str, Any]) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    summary = note.get("summary")
    if isinstance(summary, str) and summary.strip():
        sections.append(("Summary", summary.strip()))
    lines = []
    for t in note.get("transcript") or []:
        speaker = t.get("speaker") or {}
        who = speaker.get("source") if isinstance(speaker, dict) else str(speaker)
        if t.get("text"):
            lines.append(f"{who}: {t['text']}" if who else str(t["text"]))
    if lines:
        sections.append(("Transcript", "\n".join(lines)))
    return sections


class GranolaAdapter:
    source_type = SOURCE_TYPE

    def __init__(self, client: httpx.Client | None = None, sleep: Any = time.sleep) -> None:
        self._client = client
        self._sleep = sleep

    def _http(self) -> httpx.Client:
        if self._client is None:
            key = get_settings().granola_api_key.strip()
            if not key:
                raise SourceDisabled(NO_KEY)
            self._client = httpx.Client(base_url=BASE_URL, timeout=30.0,
                                        headers={"Authorization": f"Bearer {key}"})
        return self._client

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(MAX_TRIES):
            resp = self._http().get(path, params=params)
            if resp.status_code in (401, 403):
                raise SourceUnavailable("Granola API key refused (Business plan needed?)")
            if resp.status_code == 429 or resp.status_code >= 500:
                self._sleep(min(2 ** attempt, 30))
                continue
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            return data
        resp.raise_for_status()
        raise RuntimeError("granola retries exhausted")

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
        refs: list[DocumentRef] = []
        params: dict[str, Any] = {}
        if since is not None:
            params["created_after"] = since.isoformat()
        while True:
            data = self._get("/notes", params)
            for n in data.get("notes") or []:
                if n.get("id"):
                    refs.append(DocumentRef(SOURCE_TYPE, str(n["id"]), n.get("title") or "Meeting",
                                            note_date(n), path="Granola", mime="text/plain"))
            if not data.get("hasMore") or not data.get("cursor"):
                return refs
            params = {**params, "cursor": data["cursor"]}

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
        from api.parsing.extract import meeting_passages

        try:
            note = self._get(f"/notes/{ref.source_id}", {"include": "transcript"})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (404, 413):  # no summary yet / transcript too large
                raise UnsupportedFile("not available from Granola yet") from None
            raise
        ref.title = note.get("title") or ref.title
        ref.modified_at = note_date(note) or ref.modified_at
        try:
            from api.dates import fmt_date

            date_text = fmt_date(ref.modified_at) if ref.modified_at else ""
        except ImportError:
            date_text = ref.modified_at.strftime("%d %b %Y") if ref.modified_at else ""
        return list(meeting_passages(ref.title, date_text, note_sections(note)))
