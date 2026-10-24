"""Intent -> handler registry. The router only classifies; handlers do the work.

Feature modules register handlers at import time:

    from api.handlers import handler

    @handler("find_file")
    def find_file(req: HandlerRequest) -> CommandResultOut: ...

Until a feature registers its handler, dispatch returns the PROMPT-stub line.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from api.schemas import CommandResultOut, MessageResult

INTENTS = (
    "find_file", "ask_docs", "whats_due", "brief", "capture_task", "revise", "interview_prep",
    "draft_reply", "schedule", "open_tool", "unclear",
)

STUB_PROMPT = {
    "find_file": 2, "ask_docs": 2, "whats_due": 3, "brief": 3, "capture_task": 3, "revise": 4,
    "interview_prep": 4, "draft_reply": 5, "schedule": 5, "open_tool": 5,
}


@dataclass
class HandlerRequest:
    db: Session
    text: str  # the original message
    intent: str
    entities: dict[str, Any]  # RouterResult.entities (query, course, term, datetime_text, person, tool_name)
    context: dict[str, str] = field(default_factory=dict)  # e.g. {"pack_key": "course:3", "tab": "find"}


Handler = Callable[[HandlerRequest], CommandResultOut]
HANDLERS: dict[str, Handler] = {}


def handler(intent: str) -> Callable[[Handler], Handler]:
    if intent not in INTENTS:
        raise ValueError(f"unknown intent {intent}")

    def deco(fn: Handler) -> Handler:
        HANDLERS[intent] = fn
        return fn

    return deco


def dispatch(req: HandlerRequest) -> CommandResultOut:
    fn = HANDLERS.get(req.intent)
    if fn is None:
        return MessageResult(text=f"{req.intent} comes in PROMPT {STUB_PROMPT.get(req.intent, 1)}")
    return fn(req)
