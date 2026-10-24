"""Typed API contracts shared by every feature and mirrored in web/src/lib/types.ts.

The one-line rule: an ItemOut surface is icon (from `kind`) + `title` + at most one `meta`.
Everything else goes in `description`, which the UI keeps closed until tapped.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from api.config import REFUSAL

ItemKind = Literal[
    "deadline", "event", "file", "email", "note", "meeting", "answer", "task", "draft", "brief",
    "tool", "keypoint", "proposal", "source",
]


class DescField(BaseModel):
    label: str  # "Where", "About", "Course", "Reminder", ...
    value: str


class DescQuote(BaseModel):
    text: str  # verbatim quote (already code-verified when it backs an AI claim)
    doc_title: str
    location: str  # `p. 7`, `Slide 12`, `Sheet "Ratios", rows 2–40`, ...
    link: str | None = None
    laptop_only: bool = False  # true -> UI says "On your laptop" instead of a link on phones


class DescLink(BaseModel):
    label: str  # "Open in Drive", "Open in Gmail", "Open on Nexus"
    url: str | None = None
    laptop_path: str | None = None  # for laptop files: full path, shown with "On your laptop"


class DescHistory(BaseModel):
    at: datetime
    text: str  # "First seen", "Moved from Thu 5:00 PM to Fri 5:00 PM"


class Description(BaseModel):
    fields: list[DescField] = Field(default_factory=list)
    quotes: list[DescQuote] = Field(default_factory=list)
    links: list[DescLink] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    history: list[DescHistory] = Field(default_factory=list)
    note: str | None = None  # e.g. "Removed on Nexus on 22 Oct", "Fixture data (development only)"
    actions: list[ItemAction] = Field(default_factory=list)


class ItemAction(BaseModel):
    """A button inside the description. `command` is sent to POST /api/command (e.g. "/draft ...");
    `href` is opened as a link; `post` is POSTed and the result rendered."""

    label: str
    command: str | None = None
    href: str | None = None
    post: str | None = None


class ItemOut(BaseModel):
    id: str  # stable within its source type, e.g. item UUID, "doc_42", "p_812", "draft_<uuid>"
    kind: ItemKind
    title: str  # short, single line
    meta: str | None = None  # the ONE small meta value, already formatted in IST ("Fri · 5:00 PM")
    due_at: datetime | None = None
    changed: bool = False  # small dot: due date moved
    overdue: bool = False
    fixture: bool = False  # development fixtures are labelled
    description: Description = Field(default_factory=Description)
    dismiss_url: str | None = None  # POST to hide in this app only; None = not dismissable
    restore_url: str | None = None  # POST to undo


class Chip(BaseModel):
    label: str
    command: str  # usually a slash command, e.g. "/find FSA"


class Section(BaseModel):
    key: str
    title: str  # "Overdue", "Today", "Coming up", "Week ahead", "Pre-reads", ...
    items: list[ItemOut]
    tone: Literal["default", "warning"] = "default"
    collapsed: bool = False


# ---- Command results (discriminated on `type`) ----


class MessageResult(BaseModel):
    type: Literal["message"] = "message"
    text: str


class ChipsResult(BaseModel):
    type: Literal["chips"] = "chips"
    text: str | None = None
    chips: list[Chip]


class ItemsResult(BaseModel):
    type: Literal["items"] = "items"
    items: list[ItemOut]
    empty_text: str | None = None  # e.g. 'Nothing matched "FSA".'


class AnswerResult(BaseModel):
    type: Literal["answer"] = "answer"
    item: ItemOut  # title = the answer (<= 2 sentences); description.quotes = verified citations


class RefusalResult(BaseModel):
    type: Literal["refusal"] = "refusal"
    text: Literal["Not found in the documents provided."] = REFUSAL  # type: ignore[assignment]


class NavigateResult(BaseModel):
    type: Literal["navigate"] = "navigate"
    tab: Literal["today", "find", "revise", "tools", "settings"]
    params: dict[str, str] = Field(default_factory=dict)
    text: str | None = None


class PackResult(BaseModel):
    type: Literal["pack"] = "pack"
    pack_key: str
    header: str  # "Term 1 · Financial Statement Analysis · 38 items"
    sections: list[Section]
    timing_ms: dict[str, int] = Field(default_factory=dict)


class DraftResult(BaseModel):
    type: Literal["draft"] = "draft"
    draft_id: str
    to: str | None = None
    subject: str
    body: str
    gmail_compose_url: str | None = None  # None when too long for a URL -> Copy only
    note: str | None = None


class ProposalResult(BaseModel):
    type: Literal["proposal"] = "proposal"
    proposal_id: str
    item: ItemOut  # surface "<title> · <day> <start>–<end>"; description: calendar, overlaps
    confirm_token: str  # one-time; required by POST /api/actions/proposals/{id}/confirm


class AddedResult(BaseModel):
    type: Literal["added"] = "added"
    text: str  # "Added: Call the placement cell · Tomorrow 11:00 AM"
    undo_url: str | None = None
    undo_seconds: int = 5


CommandResultOut = Annotated[
    MessageResult
    | ChipsResult
    | ItemsResult
    | AnswerResult
    | RefusalResult
    | NavigateResult
    | PackResult
    | DraftResult
    | ProposalResult
    | AddedResult,
    Field(discriminator="type"),
]


class CommandIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    context: dict[str, str] = Field(default_factory=dict)  # e.g. {"tab": "revise", "pack_key": "course:3"}


class CommandOut(BaseModel):
    intent: str
    result: CommandResultOut
    debug: dict[str, Any] | None = None  # router reason etc. — development only


Description.model_rebuild()
