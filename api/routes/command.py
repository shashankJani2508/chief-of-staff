"""HTTP routes: POST /api/command, the one command box behind every tab.

Flow: classify (api/router.py) -> ambiguous: 2 chips; unclear: one clarifying line + 3 chips;
otherwise hand the request to the intent's handler via api.handlers.dispatch(). The router's
reason never reaches the surface; in development it is returned in `debug` only.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from api.config import get_settings
from api.deps import DB, User
from api.handlers import HandlerRequest, dispatch
from api.router import INTENT_SLASH, RouterResult, classify_with_mode
from api.schemas import Chip, ChipsResult, CommandIn, CommandOut, CommandResultOut, MessageResult

log = logging.getLogger("cos.command")
router = APIRouter()

UNCLEAR_TEXT = "Did you mean to find something, check deadlines or plan something?"
ERROR_TEXT = "Something went wrong. Try again."
MAX_SUBJECT = 24


def _subject(res: RouterResult, text: str) -> str:
    e = res.entities
    subject = (e.query or e.course or e.tool_name or text).strip()
    return subject if len(subject) <= MAX_SUBJECT else subject[: MAX_SUBJECT - 1].rstrip() + "…"


def _chip_label(intent: str, subject: str) -> str:
    labels = {
        "find_file": f"Find {subject} files",
        "ask_docs": f"Ask about {subject}",
        "whats_due": f"{subject} deadlines",
        "brief": "Today's brief",
        "capture_task": "Add as a task",
        "revise": f"Revise {subject}",
        "interview_prep": f"Prep for {subject}",
        "draft_reply": "Draft a reply",
        "schedule": "Block time",
        "open_tool": f"Open {subject}",
    }
    return labels.get(intent, subject)


def _chip(intent: str, res: RouterResult, text: str) -> Chip:
    # Re-send the original message under an explicit slash command, so a tap never loses details.
    return Chip(label=_chip_label(intent, _subject(res, text)), command=f"{INTENT_SLASH[intent]} {text.strip()}")


def build_result(res: RouterResult, body: CommandIn, db: DB) -> CommandResultOut:
    text = body.text
    on_find_tab = body.context.get("tab") == "find"
    if on_find_tab and (res.intent == "unclear" or (res.ambiguous and "find_file" in (res.intent, *res.alternatives))):
        # On the Find tab a bare word means "search my files": no chips needed.
        res = res.model_copy(update={"intent": "find_file", "ambiguous": False, "alternatives": []})
    if res.intent == "unclear":
        t = text.strip()
        return ChipsResult(text=UNCLEAR_TEXT, chips=[
            Chip(label="Find something", command=f"/find {t}"),
            Chip(label="Check deadlines", command=f"/due {t}"),
            Chip(label="Plan something", command=f"/schedule {t}"),
        ])
    if res.ambiguous and res.alternatives:
        return ChipsResult(chips=[_chip(res.intent, res, text), _chip(res.alternatives[0], res, text)])
    req = HandlerRequest(db=db, text=text, intent=res.intent, entities=res.entities.model_dump(),
                         context=dict(body.context))
    try:
        return dispatch(req)
    except Exception as exc:  # a broken handler must not break the command box
        db.rollback()
        log.error("handler failed intent=%s type=%s", res.intent, type(exc).__name__)
        return MessageResult(text=ERROR_TEXT)


@router.post("/api/command", response_model=CommandOut)
def command(body: CommandIn, db: DB, _user: User) -> CommandOut:
    res, mode = classify_with_mode(body.text)
    result = build_result(res, body, db)
    debug = {"reason": res.reason, "mode": mode} if get_settings().is_dev else None
    return CommandOut(intent=res.intent, result=result, debug=debug)
