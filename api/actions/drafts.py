"""Email reply drafts (PROMPT 5, Step A). The app prepares, Shashank sends.

Drafts live only in this app (encrypted `drafts` rows). Nothing here calls any Gmail write API: the
Gmail scope is read-only, and the only way a draft leaves the app is Copy or a pre-filled Gmail
compose link that Shashank opens and sends himself.

Three ways in:
- "/draft doc_<id> <instruction>": reply to that indexed email (from an email row's action)
- paste: the command text holds the email itself plus an instruction
- describe: "reply to Prof saying ..." -> search the FIND index for the likely Gmail thread and ask
  "This email?" (never assume)
"""

from __future__ import annotations

import logging
import re
import uuid
from urllib.parse import quote

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.dates import fmt_day
from api.llm import LLMError, PersonalDataBlocked, get_llm
from api.models import Document, Draft, Passage
from api.schemas import (
    Chip,
    ChipsResult,
    CommandResultOut,
    DescField,
    Description,
    DraftResult,
    ItemAction,
    ItemOut,
    MessageResult,
)

log = logging.getLogger("cos.actions.drafts")

# UNVERIFIED: Google publishes no official reference for this compose URL. The parameters below
# (view=cm, fs=1, to, su, body) are the widely used, long-standing format; Shashank opens it and
# sends himself, so a wrong format can only fail to pre-fill, never send anything.
GMAIL_COMPOSE_BASE = "https://mail.google.com/mail/?view=cm&fs=1"
MAX_URL_LEN = 2000
TOO_LONG_NOTE = "Too long for a link — use Copy"
BLOCKED_TEXT = (
    "Drafting replies to real emails needs a paid-tier Gemini key (real email text is never sent on "
    "the free tier). Paste the email instead, or see Settings → AI."
)
MAX_THREAD_CHARS = 12000

DRAFT_SYSTEM = """You write short email replies for Shashank, an MBA student. Rules:
- Use ONLY facts from Shashank's instruction and the email thread below. Nothing else.
- Any detail you do not know becomes a [placeholder in brackets], e.g. [date], [time], [file name].
- Never invent dates, numbers, names, promises or attachments.
- 3 to 6 sentences unless the instruction asks for more. Polite, short, professional.
- End the body with exactly this sign-off:
{signoff}
Return JSON {{"subject": ..., "body": ...}}. Subject: "Re: <original subject>" when there is one."""

_DOC_REF = re.compile(r"^\s*doc_(\d+)\b\s*(.*)$", re.S)
_DESCRIBE = re.compile(r"^\s*(?:please\s+)?(?:draft\s+(?:a\s+)?)?(?:reply|respond|write back|answer)\b", re.I)
_EMAIL_HINTS = re.compile(r"(^|\n)\s*(from|to|subject|sent|date)\s*:|\n\s*(dear|hi|hello)\b|wrote:", re.I)


class DraftOut(BaseModel):
    subject: str = Field(max_length=300)
    body: str = Field(max_length=6000)


def compose_url(to: str | None, subject: str, body: str) -> str | None:
    """Pre-filled Gmail compose link, or None when it would be too long for a URL."""
    url = (
        f"{GMAIL_COMPOSE_BASE}&to={quote(to or '', safe='@,')}"
        f"&su={quote(subject, safe='')}&body={quote(body, safe='')}"
    )
    return url if len(url) <= MAX_URL_LEN else None


def draft_result(d: Draft) -> DraftResult:
    url = compose_url(d.to_addr, d.subject, d.body)
    return DraftResult(
        draft_id=str(d.id), to=d.to_addr, subject=d.subject, body=d.body, gmail_compose_url=url,
        note=None if url else TOO_LONG_NOTE,
    )


def draft_to_item(d: Draft) -> ItemOut:
    """Tools tab "Recent drafts" row: subject + date meta; details inside."""
    fields = [DescField(label="To", value=d.to_addr)] if d.to_addr else []
    return ItemOut(
        id=f"draft_{d.id}", kind="draft", title=d.subject or "(no subject)",
        meta=fmt_day(d.created_at) if d.created_at else None,
        description=Description(fields=fields, note="Draft only — never sent from this app",
                                actions=[ItemAction(label="Open draft", command=f"/draft draft_{d.id}")]),
        dismiss_url=f"/api/drafts/{d.id}/dismiss", restore_url=f"/api/drafts/{d.id}/restore",
    )


def _write(db: Session, *, instruction: str, thread: str, personal: bool, to: str | None,
           doc_id: int | None) -> CommandResultOut:
    s = get_settings()
    prompt = f"INSTRUCTION FROM SHASHANK:\n{instruction.strip()}\n\nEMAIL THREAD:\n{thread[:MAX_THREAD_CHARS]}"
    try:
        out = get_llm().generate_json(
            purpose="draft_reply", system=DRAFT_SYSTEM.format(signoff=s.email_signoff), prompt=prompt,
            schema=DraftOut, personal=personal, tier="smart",
        )
    except PersonalDataBlocked:
        return MessageResult(text=BLOCKED_TEXT)
    except LLMError as exc:
        log.warning("draft llm failed type=%s", type(exc).__name__)
        return MessageResult(text="Couldn't write the draft right now. Try again in a minute.")
    body = out.body.rstrip()
    if not body.endswith(s.email_signoff.strip()):
        body = f"{body}\n\n{s.email_signoff}"
    d = Draft(thread_document_id=doc_id, to_addr=to, subject=out.subject.strip() or "Re:", body=body,
              instruction=instruction.strip() or None)
    db.add(d)
    db.flush()
    log.info("draft saved id=%s doc=%s", d.id, doc_id)
    return draft_result(d)


def _doc_text(db: Session, doc: Document) -> str:
    texts = db.scalars(select(Passage.text).where(Passage.document_id == doc.id).order_by(Passage.position))
    return f"Subject: {doc.title}\n" + "\n".join(texts)


def _doc_sender(doc: Document) -> str | None:
    extra = doc.extra or {}
    sender = extra.get("reply_to") or extra.get("from")
    if not isinstance(sender, str):
        return None
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", sender)
    return m.group(0) if m else None


def from_document(db: Session, doc_id: int, instruction: str) -> CommandResultOut:
    doc = db.get(Document, doc_id)
    if doc is None or doc.dismissed_at is not None:
        return MessageResult(text="That email isn't in the app any more.")
    if not instruction.strip():
        return MessageResult(text=f"What should the reply say? e.g. /draft doc_{doc_id} saying I'll submit Monday")
    return _write(db, instruction=instruction, thread=_doc_text(db, doc),
                  personal=doc.source_type != "fixture", to=_doc_sender(doc), doc_id=doc.id)


def _describe_query(text: str) -> str:
    """'reply to Prof Rao saying I'll submit Monday' -> 'Prof Rao' (who/what to look for)."""
    t = _DESCRIBE.sub("", text, count=1)
    t = re.sub(r"^\s*(?:to|the)\s+", "", t, flags=re.I)
    who = re.split(r"\b(?:saying|that|and say|to say|telling|asking|about)\b", t, maxsplit=1, flags=re.I)[0]
    return who.strip(" ,.") or t.strip()


def _instruction(text: str) -> str:
    m = re.search(r"\b(saying|that|to say|telling|asking)\b(.*)$", text, re.I | re.S)
    return (m.group(2).strip() if m else text.strip()) or text.strip()


def describe(db: Session, text: str, person: str | None) -> CommandResultOut:
    from api.find.search import search_documents  # lazy: owned by FIND

    query = person or _describe_query(text)
    instruction = _instruction(text)
    try:
        docs = search_documents(db, query, limit=3, filters={"source_type": "gmail"})
        if not docs:
            docs = search_documents(db, query, limit=3, filters={"source_type": "fixture", "doc_type": "email"})
    except Exception as exc:  # FIND unavailable must not break drafting
        log.warning("draft thread search failed type=%s", type(exc).__name__)
        docs = []
    if not docs:
        return MessageResult(text="I couldn't find that email. Paste it here with your instruction instead.")
    top, rest = docs[0], docs[1:3]
    chips = [Chip(label="Yes", command=f"/draft doc_{top.document_id} {instruction}")]
    chips += [Chip(label=f"Pick: {d.title[:40]}", command=f"/draft doc_{d.document_id} {instruction}") for d in rest]
    when = f" · {fmt_day(top.modified_at)}" if top.modified_at else ""
    return ChipsResult(text=f"This email? {top.title[:80]}{when}", chips=chips)


def looks_pasted(text: str) -> bool:
    return len(text) > 200 and bool(_EMAIL_HINTS.search(text))


def from_paste(db: Session, text: str) -> CommandResultOut:
    # The instruction is usually the first or last line; send both the whole paste and let the
    # prompt rules keep the model to the facts present.
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    instruction = lines[0] if _DESCRIBE.match(lines[0]) or len(lines[0]) < 120 else lines[-1]
    return _write(db, instruction=instruction, thread=text, personal=False, to=None, doc_id=None)


def draft_reply(db: Session, text: str, entities: dict[str, object]) -> CommandResultOut:
    body = text.strip()
    if body.lower().startswith("/draft"):
        body = body[len("/draft"):].strip()
    m_saved = re.match(r"^draft_([0-9a-f-]{36})$", body)
    if m_saved:
        d = db.get(Draft, uuid.UUID(m_saved.group(1)))
        return draft_result(d) if d and d.dismissed_at is None else MessageResult(text="That draft was deleted.")
    m = _DOC_REF.match(body)
    if m:
        return from_document(db, int(m.group(1)), m.group(2))
    if not body:
        return MessageResult(text="Who are you replying to? e.g. reply to Prof saying I'll submit Monday")
    if looks_pasted(body):
        return from_paste(db, body)
    person = entities.get("person")
    return describe(db, body, person if isinstance(person, str) and person else None)
