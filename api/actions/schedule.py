"""Calendar blocks (PROMPT 5, Step B): propose -> Confirm -> one events.insert -> 30 s Undo.

The only external write in the codebase. Safety:
- a proposal carries a one-time confirm token (only its sha256 is stored; 15 min expiry);
- Confirm locks the proposal row (SELECT ... FOR UPDATE), so two taps or two workers can never insert twice;
- Undo deletes exactly `created_event_id` of THAT proposal, only within `undo_until`.
v1 never edits or deletes any other event.

Calendar API calls checked against the installed google-api-python-client discovery document
(calendar.v3.json): events.list(calendarId, timeMin, timeMax, singleEvents, orderBy, maxResults),
events.insert(calendarId, body), events.delete(calendarId, eventId).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import TIMEZONE, get_settings
from api.dates import fmt_day, fmt_time, now_utc, parse_when
from api.models import CalendarProposal
from api.schemas import AddedResult, CommandResultOut, DescField, Description, ItemOut, MessageResult, ProposalResult

log = logging.getLogger("cos.actions.schedule")

TOKEN_TTL = timedelta(minutes=15)
UNDO_WINDOW = timedelta(seconds=30)
DEFAULT_DURATION = timedelta(hours=1)


class ActionError(Exception):
    """Refused action; `status` is the HTTP status the route returns."""

    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status = status
        self.text = text


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def span_label(start: datetime, end: datetime) -> str:
    """'Sat 10:00 AM–12:00 PM' (IST)."""
    return f"{fmt_day(start)} {fmt_time(start)}–{fmt_time(end)}"


_FILLER = re.compile(
    r"\b(?:please|block(?:\s+out)?|schedule|book|add|put|create|make|an?|event|slot|time|in my calendar|"
    r"on my calendar|calendar|for|from|on|at|me)\b",
    re.I,
)


def title_from(text: str, datetime_text: str | None) -> str:
    t = re.sub(r"^\s*/schedule\b", "", text, flags=re.I)
    if datetime_text:
        t = re.sub(re.escape(datetime_text), " ", t, flags=re.I)
    m = re.search(r"\bfor\s+(.+)$", t, re.I)
    if m and not re.fullmatch(r"\s*\d+\s*(?:hours?|hrs?|mins?|minutes?)\s*", m.group(1)):
        t = m.group(1)
    t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:hours?|hrs?|hr|minutes?|mins?|min)\b", " ", t, flags=re.I)
    t = _FILLER.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip(" ,.-")
    return (t[:1].upper() + t[1:])[:120] if t else "Focus block"


def _overlaps(db: Session, calendar_id: str, start: datetime, end: datetime) -> tuple[list[str], str | None]:
    """Titles of events overlapping the block (read-only), or a one-line note when we can't check."""
    from api.google_client import GoogleNotConnected, google_service

    try:
        svc = google_service(db, "calendar", "v3")
        resp = svc.events().list(
            calendarId=calendar_id, timeMin=start.isoformat(), timeMax=end.isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=10,
        ).execute()
    except GoogleNotConnected:
        return [], "Connect Google to check overlaps"
    except Exception as exc:
        log.warning("overlap check failed type=%s", type(exc).__name__)
        return [], "Couldn't check overlaps right now"
    return [str(e.get("summary") or "(busy)") for e in resp.get("items", [])], None


def propose(db: Session, text: str, entities: dict[str, Any], *, now: datetime | None = None) -> CommandResultOut:
    now = now or now_utc()
    dt_text = entities.get("datetime_text") if isinstance(entities.get("datetime_text"), str) else None
    when = parse_when(dt_text or text, now) or (parse_when(text, now) if dt_text else None)
    if when is None or not when.has_time:
        return MessageResult(text="When should I block it? e.g. block Sat 10 to 12 for FSA revision")
    notes: list[str] = []
    end = when.end
    if end is None or end <= when.start:
        end = when.start + (when.duration or DEFAULT_DURATION)
        if when.duration is None:
            notes.append("No length given, so I proposed 1 hour.")
    title = title_from(text, dt_text)
    calendar_id = get_settings().calendar_id
    token = secrets.token_urlsafe(24)
    p = CalendarProposal(
        title=title, start_at=when.start, end_at=end, calendar_id=calendar_id,
        confirm_token_hash=_hash(token), token_expires_at=now + TOKEN_TTL, status="proposed",
    )
    db.add(p)
    db.flush()
    overlaps, check_note = _overlaps(db, calendar_id, when.start, end)
    fields = [DescField(label="Calendar", value=calendar_id)]
    fields += [DescField(label="Overlaps with", value=o) for o in overlaps]
    if check_note:
        notes.append(check_note)
    item = ItemOut(
        id=f"proposal_{p.id}", kind="proposal", title=f"{title} · {span_label(when.start, end)}",
        description=Description(fields=fields, note=" ".join(notes) or None),
    )
    log.info("proposal created id=%s overlaps=%d", p.id, len(overlaps))
    return ProposalResult(proposal_id=str(p.id), item=item, confirm_token=token)


def _locked(db: Session, proposal_id: uuid.UUID) -> CalendarProposal:
    p = db.scalars(
        select(CalendarProposal).where(CalendarProposal.id == proposal_id).with_for_update()
    ).first()
    if p is None:
        raise ActionError(404, "Proposal not found")
    return p


def confirm(db: Session, proposal_id: uuid.UUID, token: str, *, now: datetime | None = None) -> AddedResult:
    now = now or now_utc()
    p = _locked(db, proposal_id)
    valid = hmac.compare_digest(p.confirm_token_hash, _hash(token or ""))
    if not valid or p.status != "proposed" or p.token_expires_at <= now:
        log.info("confirm refused id=%s status=%s", p.id, p.status)
        raise ActionError(400, "This confirm link is invalid or expired. Ask again to get a new one.")
    from api.google_client import GoogleNotConnected, google_service

    body = {
        "summary": p.title,
        "start": {"dateTime": p.start_at.isoformat(), "timeZone": TIMEZONE},
        "end": {"dateTime": p.end_at.isoformat(), "timeZone": TIMEZONE},
    }
    try:
        created = google_service(db, "calendar", "v3").events().insert(
            calendarId=p.calendar_id, body=body
        ).execute()
    except GoogleNotConnected as exc:
        raise ActionError(409, "Connect Google first (Settings).") from exc
    except Exception as exc:
        p.status = "failed"
        db.flush()
        log.warning("calendar insert failed id=%s type=%s", p.id, type(exc).__name__)
        raise ActionError(502, "Google Calendar didn't accept the event. Nothing was added.") from exc
    p.created_event_id = str(created.get("id"))
    p.status = "confirmed"
    p.confirmed_at = now
    p.undo_until = now + UNDO_WINDOW
    db.flush()
    log.info("calendar event created proposal=%s", p.id)
    return AddedResult(
        text=f"Added to Calendar · {span_label(p.start_at, p.end_at)}",
        undo_url=f"/api/actions/proposals/{p.id}/undo", undo_seconds=int(UNDO_WINDOW.total_seconds()),
    )


def undo(db: Session, proposal_id: uuid.UUID, *, now: datetime | None = None) -> MessageResult:
    now = now or now_utc()
    p = _locked(db, proposal_id)
    if p.status != "confirmed" or not p.created_event_id or p.undo_until is None or now > p.undo_until:
        raise ActionError(400, "Too late to undo here. Delete it in Google Calendar if needed.")
    from api.google_client import google_service

    try:
        google_service(db, "calendar", "v3").events().delete(
            calendarId=p.calendar_id, eventId=p.created_event_id
        ).execute()
    except Exception as exc:
        log.warning("calendar undo failed id=%s type=%s", p.id, type(exc).__name__)
        raise ActionError(502, "Couldn't remove it. Delete it in Google Calendar.") from exc
    p.status = "undone"
    db.flush()
    return MessageResult(text="Removed from Calendar.")


def cancel(db: Session, proposal_id: uuid.UUID) -> MessageResult:
    p = _locked(db, proposal_id)
    if p.status == "proposed":
        p.status = "cancelled"
        db.flush()
    return MessageResult(text="Cancelled. Nothing was added.")
