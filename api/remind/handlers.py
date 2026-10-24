"""Command handlers for remind: whats_due, brief, capture_task.

Importing this module also registers remind's scheduled jobs (reminders, daily_brief, sync_nexus,
sync_calendar) and its development fixtures startup hook.
"""

from __future__ import annotations

from typing import Any

import api.dev.fixtures_remind  # noqa: F401, E402, I001  (registers the dev fixture startup hook)
from api.handlers import HandlerRequest, handler
from api.remind import brief as _brief  # noqa: F401  (registers daily_brief job)
from api.remind import reminders as _reminders  # noqa: F401  (registers reminders job)
from api.remind.clock import now_utc, parse_when, to_ist
from api.remind.tasks import capture
from api.remind.today import collect, row
from api.schemas import CommandResultOut, ItemOut, ItemsResult, NavigateResult
from api.sources import calendar as _calendar  # noqa: F401  (registers sync_calendar job)
from api.sources import nexus as _nexus  # noqa: F401  (registers sync_nexus job)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


@handler("whats_due")
def whats_due(req: HandlerRequest) -> CommandResultOut:
    now = now_utc()
    params: dict[str, str] = {}
    course = (req.entities.get("course") or "").strip() or None
    when_text = (req.entities.get("datetime_text") or "").strip()
    day = None
    if when_text:
        w = parse_when(when_text, now=now)
        if w is not None:
            day = to_ist(w.start).date()
            params["date"] = day.isoformat()
    if course:
        params["course"] = course
    b = collect(req.db, now, day=day, course=course)
    due_today = [i for i in b.today if i.kind != "event"]
    parts = [f"{_plural(len(due_today), 'item')} due"]
    if b.overdue:
        parts.append(f"{len(b.overdue)} overdue")
    if b.coming_up:
        parts.append(f"{len(b.coming_up)} coming up")
    return NavigateResult(tab="today", params=params, text=" · ".join(parts))


@handler("brief")
def brief(req: HandlerRequest) -> CommandResultOut:
    content: dict[str, Any] = _brief.build_brief(req.db, now=now_utc())
    items = [ItemOut.model_validate(it) for s in content["sections"] for it in s["items"]]
    return ItemsResult(items=items, empty_text=content["summary"])


@handler("capture_task")
def capture_task(req: HandlerRequest) -> CommandResultOut:
    hint = (req.entities.get("datetime_text") or "").strip() or None
    result = capture(req.db, req.text, when_hint=hint)
    req.db.commit()
    return result


__all__ = ["brief", "capture_task", "row", "whats_due"]
