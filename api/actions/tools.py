"""Tools tab (PROMPT 5, Step C): Shashank's own AI tools, one tap to open.

Rows are one line (kind "tool", the name, no meta); the purpose and the "Open" link live in the
description. `open_tool` matches by name or alias with rapidfuzz; ties become chips, never a guess.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator
from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import Tool
from api.schemas import (
    Chip,
    ChipsResult,
    CommandResultOut,
    DescField,
    Description,
    ItemAction,
    ItemOut,
    ItemsResult,
    MessageResult,
)

MATCH_MIN = 70  # rapidfuzz score (0-100) a name/alias must reach
TIE_GAP = 8  # candidates within this many points of the best are "ambiguous"


def _check_url(v: str) -> str:
    p = urlparse(v.strip())
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError("url must start with http:// or https://")
    return v.strip()


class ToolIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    description: str | None = Field(default=None, max_length=500)
    url: str = Field(min_length=8, max_length=2000)
    position: int | None = None

    _url = field_validator("url")(_check_url)


class ToolPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    aliases: list[str] | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None, max_length=500)
    url: str | None = Field(default=None, max_length=2000)
    position: int | None = None

    @field_validator("url")
    @classmethod
    def _u(cls, v: str | None) -> str | None:
        return None if v is None else _check_url(v)


def is_fixture(t: Tool) -> bool:
    return "(fixture)" in t.name


def tool_to_item(t: Tool) -> ItemOut:
    fields = [DescField(label="About", value=t.description)] if t.description else []
    if t.aliases:
        fields.append(DescField(label="Also called", value=", ".join(t.aliases)))
    return ItemOut(
        id=f"tool_{t.id}", kind="tool", title=t.name, fixture=is_fixture(t),
        description=Description(
            fields=fields, actions=[ItemAction(label="Open", href=t.url)],
            note="Fixture data (development only)" if is_fixture(t) else None,
        ),
    )


def list_tools(db: Session) -> list[Tool]:
    return list(db.scalars(select(Tool).order_by(Tool.position, Tool.id)))


def create_tool(db: Session, data: ToolIn) -> Tool:
    pos = data.position
    if pos is None:
        pos = (db.scalar(select(func.max(Tool.position))) or 0) + 1
    t = Tool(name=data.name.strip(), aliases=[a.strip() for a in data.aliases if a.strip()],
             description=data.description, url=data.url, position=pos)
    db.add(t)
    db.flush()
    return t


def update_tool(db: Session, t: Tool, data: ToolPatch) -> Tool:
    for key, val in data.model_dump(exclude_unset=True).items():
        if val is not None or key == "description":
            setattr(t, key, val)
    db.flush()
    return t


def reorder(db: Session, ids: list[int]) -> None:
    tools = {t.id: t for t in list_tools(db)}
    for pos, tid in enumerate(ids):
        if tid in tools:
            tools[tid].position = pos
    db.flush()


def _norm(s: str) -> str:
    s = re.sub(r"\(fixture\)", "", s.lower())
    s = re.sub(r"^\s*(?:open|launch|start|run)\s+(?:the\s+|my\s+)?", "", s)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def match_tools(db: Session, query: str) -> list[tuple[Tool, float]]:
    q = _norm(query)
    if not q:
        return []
    scored = []
    for t in list_tools(db):
        names = [t.name, *(t.aliases or [])]
        best = max(fuzz.WRatio(q, _norm(n)) for n in names)
        if any(_norm(n) == q for n in names):
            best = 101.0  # exact name/alias always wins
        if best >= MATCH_MIN:
            scored.append((t, float(best)))
    return sorted(scored, key=lambda x: -x[1])


def open_tool(db: Session, query: str) -> CommandResultOut:
    matches = match_tools(db, query)
    if not matches:
        if not list_tools(db):
            return MessageResult(text="No tools yet. Add them in Settings → Tools.")
        return MessageResult(text="No tool matches that. Your tools are in the Tools tab.")
    best = matches[0][1]
    close = [t for t, s in matches if best - s <= TIE_GAP]
    if len(close) > 1 and best < 101:
        return ChipsResult(text="Which tool?", chips=[Chip(label=t.name, command=f"/tool {t.name}") for t in close[:4]])
    return ItemsResult(items=[tool_to_item(matches[0][0])])
