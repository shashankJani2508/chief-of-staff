"""The router: classify one command-box message into one intent. It never executes or answers anything.

Slash commands route in code with zero LLM calls. Everything else is ONE fast-tier LLM call
(temperature 0; the provider retries invalid JSON once) with the intent table and few-shot examples.
If the provider still fails, the result is "unclear" so the UI asks instead of guessing.
The LLM output is then sanitised in code: alternatives only when ambiguous, at most 2, never the
intent itself; datetime_text must be copied verbatim from the message (dates are parsed in code,
in IST, by api/dates.py). Command-box text is not personal source data, so personal=False.
"""

from __future__ import annotations

import logging
import time
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from api.dates import when_span

log = logging.getLogger("cos.router")

Intent = Literal[
    "find_file", "ask_docs", "whats_due", "brief", "capture_task", "revise", "interview_prep",
    "draft_reply", "schedule", "open_tool", "unclear",
]

SLASH: dict[str, Intent] = {
    "/find": "find_file",
    "/ask": "ask_docs",  # not in PROMPT 1's list; needed so a chip can pick ask_docs
    "/due": "whats_due",
    "/brief": "brief",
    "/task": "capture_task",
    "/revise": "revise",
    "/prep": "interview_prep",
    "/draft": "draft_reply",
    "/schedule": "schedule",
    "/tool": "open_tool",
}
INTENT_SLASH: dict[str, str] = {v: k for k, v in SLASH.items()}


class RouterEntities(BaseModel):
    query: str | None = None
    course: str | None = None
    term: str | None = None
    datetime_text: str | None = None  # copied from the message as written; parsed later in code
    person: str | None = None
    tool_name: str | None = None


class RouterResult(BaseModel):
    intent: Intent
    ambiguous: bool = False
    alternatives: list[Intent] = Field(default_factory=list)
    entities: RouterEntities = Field(default_factory=RouterEntities)
    reason: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> RouterResult:
        """Normalise rather than reject, so a near-miss LLM answer is still usable."""
        alts: list[Intent] = []
        for a in self.alternatives:
            if a != self.intent and a != "unclear" and a not in alts:
                alts.append(a)
        if self.intent == "unclear" or not self.ambiguous or not alts:
            self.ambiguous, alts = False, []
        self.alternatives = alts[:2]
        return self


SYSTEM_PROMPT = """You are the intent router for a personal "Chief of Staff" app used by one MBA student.
Classify the user's message into exactly ONE intent. You only classify: never answer the message,
never execute anything, never invent facts. Reply with JSON matching the schema.

INTENTS
- find_file: locate a file, note, sheet, deck or email by name or topic ("where's my CV", "FSA ratios sheet", "my CV").
- ask_docs: a question whose answer is written INSIDE his documents, emails or meeting notes
  ("what growth rate did I assume in the FSA model", "what did the professor say about pricing").
- whats_due: deadlines, due dates, submissions, what is coming up, or whether a deadline changed
  ("what's due this week", "FSA report due?").
- brief: the overview of today or the week ("what's my day", "what's today looking like").
- capture_task: add a task or reminder inside the app. "remind me to ..." is ALWAYS capture_task, even with a time.
- revise: gather all material for a subject or term to revise
  ("revise term 1 accounting", "go through everything from term 1 marketing").
- interview_prep: get ready for an interview ("prep me for Thursday's interview").
  Preparation, NOT a calendar entry, even if a day is mentioned.
- draft_reply: write an email reply or message (draft only) ("reply to Prof saying I'll submit Monday").
- schedule: create a calendar block or event. "block", "book", "schedule time" = schedule.
- open_tool: open one of his own AI tools or apps ("open the cricket optimizer").
- unclear: you cannot tell what he wants, even with two guesses ("hmm", "ok", "?").

AMBIGUITY RULES
- Set ambiguous=true ONLY when the message is so short or bare (e.g. just a course name or acronym like "FSA")
  that two intents are genuinely equally likely. Then put the single most likely intent in "intent" and
  1-2 other plausible intents in "alternatives". For a bare subject name: intent find_file, alternatives ["whats_due"].
- If the message contains any clear signal word (due, deadline, remind, block, reply, open, revise, prep,
  interview, what/how/why question, "my <thing>", a file type like sheet/deck/report/notes), it is NOT ambiguous:
  ambiguous=false and alternatives=[].
- A file name or "my <document>" is find_file, not ambiguous.

ENTITIES (copy words from the message; use null when absent)
- query: the main subject words (e.g. "FSA", "CV", "pricing").
- course / term: a course or term mentioned ("marketing", "term 1").
- datetime_text: the date/time words EXACTLY as written in the message (e.g. "tomorrow 9am",
  "Sat 10 to 12"), else null. Never convert or reformat dates.
- person: a person mentioned ("Prof", "the professor").
- tool_name: the tool to open, for open_tool.
- reason: one short sentence.

EXAMPLES (message -> intent)
1. "FSA" -> find_file, ambiguous=true, alternatives=["whats_due"] (one bare word: files or deadlines)
2. "FSA report due?" -> whats_due (asks about a deadline)
3. "FSA ratios sheet" -> find_file (names a file)
4. "what growth rate did I assume in the FSA model" -> ask_docs (answer is inside a document)
5. "remind me to submit FSA tomorrow 9am" -> capture_task, datetime_text="tomorrow 9am"
   ("remind me" is a task, not a calendar block)
6. "block 2 hours tomorrow for FSA" -> schedule, datetime_text="2 hours tomorrow" ("block" means a calendar event)
7. "reply to the FSA email saying I'll send it tonight" -> draft_reply (asks for a reply)
8. "interview Thursday, get me ready" -> interview_prep (preparation, not a calendar entry)
9. "what's today looking like" -> brief (the day overview)
10. "go through everything from term 1 marketing" -> revise, course="marketing", term="term 1"
11. "my CV" -> find_file (names a file)
12. "open the cricket optimizer" -> open_tool, tool_name="cricket optimizer"
13. "did the case 4 deadline change?" -> whats_due (deadline status)
14. "what did the professor say about pricing in yesterday's meeting" -> ask_docs (answer lives in meeting notes)
"""


def _slash(text: str) -> RouterResult | None:
    stripped = text.strip()
    if not stripped.startswith("/"):
        return None
    cmd, _, rest = stripped.partition(" ")
    intent = SLASH.get(cmd.lower())
    if intent is None:
        return None
    rest = rest.strip()
    ent = RouterEntities(query=rest or None, datetime_text=when_span(rest) if rest else None)
    if intent == "open_tool":
        ent.tool_name = rest or None
    if intent == "revise":
        ent.course = rest or None
    return RouterResult(intent=intent, entities=ent, reason="slash command")


def _sanitise(res: RouterResult, text: str) -> RouterResult:
    ent = res.entities
    for name in ("query", "course", "term", "datetime_text", "person", "tool_name"):
        val = getattr(ent, name)
        if isinstance(val, str):
            val = val.strip() or None
            setattr(ent, name, val)
    if ent.datetime_text and ent.datetime_text.lower() not in text.lower():
        ent.datetime_text = when_span(text)  # LLM reformatted it: fall back to the verbatim span
    elif ent.datetime_text:
        i = text.lower().index(ent.datetime_text.lower())
        ent.datetime_text = text[i : i + len(ent.datetime_text)]
    return RouterResult.model_validate(res.model_dump())  # re-run the consistency normaliser


def classify_with_mode(text: str) -> tuple[RouterResult, str]:
    """(result, mode) where mode is "slash", "llm" or "fallback" (provider failed -> unclear)."""
    if (res := _slash(text)) is not None:
        return res, "slash"
    from api.llm import LLMError, get_llm

    started = time.monotonic()
    try:
        out = get_llm().generate_json(
            purpose="router", system=SYSTEM_PROMPT, prompt=f"Message: {text.strip()}",
            schema=RouterResult, personal=False, tier="fast",
        )
    except LLMError as exc:
        log.warning("router fallback type=%s ms=%d", type(exc).__name__, int((time.monotonic() - started) * 1000))
        return RouterResult(intent="unclear", reason="classifier unavailable"), "fallback"
    res = _sanitise(out, text)
    log.info("router intent=%s ambiguous=%s ms=%d", res.intent, res.ambiguous,
             int((time.monotonic() - started) * 1000))
    return res, "llm"


def classify(text: str) -> RouterResult:
    return classify_with_mode(text)[0]
