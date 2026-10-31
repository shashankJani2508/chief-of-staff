"""Gmail connector (scope gmail.readonly). Read-only: users.getProfile, messages.list/get,
messages.attachments.get and history.list only. Nothing is sent, labelled, archived or marked read.

Scope of sync (Q7): messages after GMAIL_SINCE (YYYY-MM-DD). Empty -> the last 90 days
(GMAIL_DEFAULT_DAYS before today in IST). That default date is computed once and kept in the cursor
("since_default": true), so it does not move every day and force a daily full re-listing.

Incremental strategy (verified in the bundled gmail.v1 discovery doc for history.list): keep the
mailbox historyId in sources.cursor and call history.list(startHistoryId=...). "Supplying an invalid
or out of date startHistoryId typically returns an HTTP 404 ... your application should perform a
full sync" -> on 404 (or first run, or a changed GMAIL_SINCE) we do a full listing with
q="after:YYYY/MM/DD" (search operators: https://support.google.com/mail/answer/7190).
Docs: https://developers.google.com/workspace/gmail/api/guides/sync

One Document per message. Attachments (PDF/DOCX/PPTX/XLSX under GMAIL_ATTACHMENT_MAX_MB) are parsed
into extra passages of that SAME document, after the email passages, with locations prefixed
`Attachment "<name>" › ...`. Decision: an answer from an attachment then cites the email it came
with, and deleting the email hides its attachments too. Raw attachment bytes are never stored.
"""

from __future__ import annotations

import base64
import logging
import re
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from api.config import get_settings
from api.parsing import ParsedPassage, ParseError, UnsupportedFile, extract_passages
from api.sources.base import DocumentRef, ItemGone, get_source_row

log = logging.getLogger("cos.sources.gmail")

IST = ZoneInfo("Asia/Kolkata")

SOURCE_TYPE = "gmail"
NUM_RETRIES = 4  # googleapiclient retries 429/5xx with exponential backoff
ATTACHMENT_EXT = (".pdf", ".docx", ".pptx", ".xlsx")
SKIP_LABELS = {"DRAFT", "SPAM", "TRASH"}
GMAIL_DEFAULT_DAYS = 90  # GMAIL_SINCE empty -> this many days back


# ---- pure helpers (unit-tested) -----------------------------------------------------------------


def gmail_link(thread_id: str) -> str:
    # UNVERIFIED: this URL format is widely used but not documented by Google. "u/0" is the first
    # signed-in account in the browser; if Shashank is signed in to several, it may open another one.
    return f"https://mail.google.com/mail/u/0/#all/{thread_id}"


def _b64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


class _TextFromHTML(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "head"):
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "head"):
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _TextFromHTML()
    p.feed(html)
    p.close()
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in "".join(p.parts).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


_WROTE = re.compile(r"^\s*On .{3,200} wrote:\s*$")


def strip_quoted(text: str) -> str:
    """Conservative: drop '>' lines, and an "On ... wrote:" line only when what follows it is quoted
    (or nothing). Anything else is kept as is (the brief allows keeping full text when unsure)."""
    lines = text.splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        if line.lstrip().startswith(">"):
            continue
        if _WROTE.match(line):
            rest = [ln for ln in lines[i + 1:] if ln.strip()]
            if not rest or rest[0].lstrip().startswith(">"):
                continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _walk_parts(part: dict[str, Any]) -> list[dict[str, Any]]:
    out = [part]
    for child in part.get("parts") or []:
        out.extend(_walk_parts(child))
    return out


def extract_body(payload: dict[str, Any]) -> str:
    """Prefer text/plain; else HTML stripped with the stdlib parser. Attachments are skipped."""
    parts = [p for p in _walk_parts(payload) if not p.get("filename")]
    for want in ("text/plain", "text/html"):
        texts = [_b64(p["body"]["data"]).decode("utf-8", "replace")
                 for p in parts if p.get("mimeType") == want and (p.get("body") or {}).get("data")]
        if texts:
            body = "\n\n".join(texts)
            return strip_quoted(html_to_text(body) if want == "text/html" else body)
    return ""


def attachment_parts(payload: dict[str, Any], max_mb: int) -> tuple[list[dict[str, Any]], list[str]]:
    """(parseable attachment parts under the cap, names skipped for size)."""
    keep: list[dict[str, Any]] = []
    too_big: list[str] = []
    for p in _walk_parts(payload):
        name = p.get("filename") or ""
        body = p.get("body") or {}
        if not name or not name.lower().endswith(ATTACHMENT_EXT) or not (body.get("attachmentId") or body.get("data")):
            continue
        if int(body.get("size") or 0) > max_mb * 1024 * 1024:
            too_big.append(name)
        else:
            keep.append(p)
    return keep, too_big


def headers_of(payload: dict[str, Any]) -> dict[str, str]:
    return {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers") or []}


def _sender_name(from_header: str) -> str:
    m = re.match(r'\s*"?([^"<]+?)"?\s*<', from_header)
    return m.group(1).strip() if m else from_header.strip()


def _date_text(dt: datetime) -> str:
    try:
        from api.dates import fmt_date

        return fmt_date(dt)
    except ImportError:  # router builder's module not there yet
        return dt.strftime("%d %b %Y")


def effective_since(setting: str, cursor: dict[str, Any], *, today: date | None = None) -> tuple[str, bool]:
    """(YYYY-MM-DD to sync from, whether it is the 90-day default)."""
    if setting.strip():
        return setting.strip(), False
    if cursor.get("since_default") and cursor.get("since"):
        return str(cursor["since"]), True
    today = today or datetime.now(IST).date()
    return (today - timedelta(days=GMAIL_DEFAULT_DAYS)).isoformat(), True


# ---- adapter ------------------------------------------------------------------------------------


def _service(db: Session) -> Any:
    from api.google_client import google_service

    return google_service(db, "gmail", "v1")


def _status(exc: Exception) -> int | None:
    return getattr(getattr(exc, "resp", None), "status", None)


class GmailAdapter:
    source_type = SOURCE_TYPE

    def __init__(self, service: Any | None = None) -> None:
        self._svc = service
        self.unreadable: list[tuple[str, str]] = []  # (attachment name, reason) for sync.py to record

    def svc(self, db: Session) -> Any:
        if self._svc is None:
            self._svc = _service(db)
        return self._svc

    def _full_list(self, db: Session, since: str) -> list[str]:
        q = "after:" + since.replace("-", "/")
        ids: list[str] = []
        token: str | None = None
        while True:
            resp = self.svc(db).users().messages().list(userId="me", q=q, pageToken=token, maxResults=500) \
                .execute(num_retries=NUM_RETRIES)
            ids.extend(m["id"] for m in resp.get("messages", []))
            token = resp.get("nextPageToken")
            if not token:
                return ids

    def _history(self, db: Session, start: str) -> tuple[list[str], list[str], str]:
        added: list[str] = []
        deleted: list[str] = []
        token: str | None = None
        latest = start
        while True:
            resp = self.svc(db).users().history().list(
                userId="me", startHistoryId=start, pageToken=token,
                historyTypes=["messageAdded", "messageDeleted"],
            ).execute(num_retries=NUM_RETRIES)
            for h in resp.get("history", []):
                for a in h.get("messagesAdded", []):
                    msg = a.get("message", {})
                    if not SKIP_LABELS & set(msg.get("labelIds") or []):
                        added.append(msg["id"])
                for d in h.get("messagesDeleted", []):
                    deleted.append(d.get("message", {})["id"])
            latest = str(resp.get("historyId") or latest)
            token = resp.get("nextPageToken")
            if not token:
                return added, deleted, latest

    def list_changed(self, db: Session, since: datetime | None) -> list[DocumentRef]:
        row = get_source_row(db, SOURCE_TYPE)
        cursor = dict(row.cursor or {})
        gmail_since, is_default = effective_since(get_settings().gmail_since, cursor)
        added: list[str] = []
        deleted: list[str] = []
        new_hid: str | None = None
        if cursor.get("history_id") and cursor.get("since") == gmail_since:
            try:
                added, deleted, new_hid = self._history(db, str(cursor["history_id"]))
            except Exception as exc:
                if _status(exc) != 404:
                    raise
                log.info("gmail history expired; full sync")
        if new_hid is None:
            new_hid = str(self.svc(db).users().getProfile(userId="me").execute(num_retries=NUM_RETRIES)
                          .get("historyId"))
            added = self._full_list(db, gmail_since)
        row.cursor = {"history_id": new_hid, "since": gmail_since}
        if is_default:
            row.cursor["since_default"] = True
        gone = set(deleted)
        refs = [DocumentRef(SOURCE_TYPE, mid, "Email", deleted=True) for mid in dict.fromkeys(deleted)]
        refs += [DocumentRef(SOURCE_TYPE, mid, "Email") for mid in dict.fromkeys(added) if mid not in gone]
        return refs

    def fetch_passages(self, db: Session, ref: DocumentRef) -> list[ParsedPassage]:
        """Fills ref.title/link/modified_at/extra from the message, then returns its passages."""
        from api.parsing.extract import email_passages

        s = get_settings()
        try:
            msg = self.svc(db).users().messages().get(userId="me", id=ref.source_id, format="full") \
                .execute(num_retries=NUM_RETRIES)
        except Exception as exc:
            if _status(exc) == 404:  # deleted, or moved to spam/trash, after it was listed
                raise ItemGone(ref.source_id) from exc
            raise
        payload = msg.get("payload") or {}
        h = headers_of(payload)
        subject = h.get("subject") or "(no subject)"
        sent = datetime.fromtimestamp(int(msg.get("internalDate", "0")) / 1000, tz=UTC)
        thread_id = msg.get("threadId") or ref.source_id
        ref.title = subject
        ref.modified_at = sent
        ref.link = gmail_link(thread_id)
        ref.mime = "message/rfc822"
        ref.path = f"Gmail › {subject}"
        # from/to/reply_to are the raw headers (encrypted with the document); drafts reply to
        # reply_to when the sender set one, else to from.
        ref.extra = {"subject": subject, "from": h.get("from", ""), "to": h.get("to", ""),
                     "reply_to": h.get("reply-to", ""), "date": sent.isoformat(), "thread_id": thread_id}

        date_text = _date_text(sent)
        passages = list(email_passages(subject, _sender_name(h.get("from", "")), date_text,
                                       extract_body(payload) or subject))
        keep, too_big = attachment_parts(payload, s.gmail_attachment_max_mb)
        self.unreadable.extend((n, f"attachment over {s.gmail_attachment_max_mb} MB") for n in too_big)
        for part in keep:
            name = part["filename"]
            body = part.get("body") or {}
            try:
                if body.get("data"):
                    data = _b64(body["data"])
                else:
                    att = self.svc(db).users().messages().attachments().get(
                        userId="me", messageId=ref.source_id, id=body["attachmentId"],
                    ).execute(num_retries=NUM_RETRIES)
                    data = _b64(att.get("data", ""))
                parsed = extract_passages(data, name, part.get("mimeType"))
            except (ParseError, UnsupportedFile) as exc:
                self.unreadable.append((name, type(exc).__name__))
                continue
            passages.extend(ParsedPassage(f'Attachment "{name}" › {p.location}', p.text, 0) for p in parsed)
        return [ParsedPassage(p.location, p.text, i) for i, p in enumerate(passages)]
