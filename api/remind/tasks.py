"""Task capture (PROMPT 3 Step F): "remind me to <x> <when>" -> a task with a T-60 reminder.

The when-part is parsed in code (api/dates.py via api.remind.clock), never by the LLM. We split the
message by finding the longest tail that parses as a time and starts with a time-ish word, so
"call the placement cell tomorrow 11am" -> title "Call the placement cell", when "tomorrow 11am".
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from api.models import Item
from api.remind.clock import When, fmt_due, now_utc, parse_when
from api.remind.reminders import cancel_for_item, schedule_for_item
from api.remind.render import add_history
from api.schemas import AddedResult

_PREFIX = re.compile(
    r"^\s*(?:/task\s+|/remind\s+|(?:please\s+)?remind\s+me\s+(?:to\s+|about\s+)?|add\s+(?:a\s+)?(?:task|todo)\s*:?\s*(?:to\s+)?"
    r"|(?:new\s+)?(?:task|todo)\s*:\s*)",
    re.IGNORECASE,
)
_TIMEISH = re.compile(
    r"^(?:on|at|by|in|today|tonight|tomorrow|tmrw|tmr|next|this|mon|tue|wed|thu|fri|sat|sun|\d)", re.IGNORECASE
)
_TRAILING_JOINERS = re.compile(r"\s+(?:on|at|by|for)$", re.IGNORECASE)


@dataclass
class ParsedTask:
    title: str
    when: When | None
    when_text: str | None  # the text we tried as a time (None = none found)


def _clean_title(raw: str) -> str:
    t = _TRAILING_JOINERS.sub("", raw.strip().rstrip(".,;:!"))
    t = re.sub(r"\s+", " ", t).strip()
    return (t[:1].upper() + t[1:])[:200] if t else ""


def split_task(text: str, *, now: datetime | None = None, when_hint: str | None = None) -> ParsedTask:
    now = now or now_utc()
    body = _PREFIX.sub("", text.strip(), count=1).strip()
    if when_hint and when_hint.strip() and when_hint.lower() in body.lower():
        idx = body.lower().rfind(when_hint.lower())
        w = parse_when(when_hint, now=now)
        if w is not None:
            return ParsedTask(_clean_title(body[:idx] + body[idx + len(when_hint):]), w, when_hint)
    tokens = body.split()
    for i in range(1, len(tokens)):
        tail = " ".join(tokens[i:])
        if not _TIMEISH.match(tail):
            continue
        w = parse_when(tail, now=now)
        if w is not None:
            return ParsedTask(_clean_title(" ".join(tokens[:i])), w, tail)
    # A time-looking tail we could not parse: keep the whole text as the title, say so.
    tried = next((" ".join(tokens[i:]) for i in range(1, len(tokens)) if _TIMEISH.match(tokens[i])), None)
    return ParsedTask(_clean_title(body), None, tried)


def create_task(db: Session, title: str, when: When | None, *, now: datetime | None = None) -> Item:
    now = now or now_utc()
    has_time = bool(when and when.has_time)
    payload = {"fields": [{"label": "Source", "value": "Added by you"}], "has_time": has_time}
    item = Item(kind="task", source_type="app", source_id=f"task:{uuid.uuid4()}", title=title,
                due_at=when.start if when else None, payload=payload)
    if when and not has_time:
        item.meta = None
    db.add(item)
    db.flush()
    add_history(db, item, "created", "Added", now=now)
    schedule_for_item(db, item, now=now)
    return item


def capture(db: Session, text: str, *, now: datetime | None = None, when_text: str | None = None,
            when_hint: str | None = None) -> AddedResult:
    """Command box / POST /api/tasks. Always creates the task; Undo = dismiss."""
    now = now or now_utc()
    if when_text:
        parsed = ParsedTask(_clean_title(_PREFIX.sub("", text, count=1)), parse_when(when_text, now=now), when_text)
    else:
        parsed = split_task(text, now=now, when_hint=when_hint)
    title = parsed.title or "Untitled task"
    item = create_task(db, title, parsed.when, now=now)
    if parsed.when is None:
        suffix = "no time set" if parsed.when_text is None else "couldn't read the time, so no time set"
    elif parsed.when.has_time:
        suffix = fmt_due(parsed.when.start, now).replace(" · ", " ")
    else:
        suffix = fmt_due(parsed.when.start, now).split(" · ")[0] + " (no time)"
    return AddedResult(text=f"Added: {title} · {suffix}", undo_url=f"/api/items/{item.id}/dismiss")


def complete_task(db: Session, item: Item, *, now: datetime | None = None) -> None:
    now = now or now_utc()
    if item.completed_at is None:
        item.completed_at = now
        cancel_for_item(db, item)
        add_history(db, item, "completed", "Completed", now=now)
