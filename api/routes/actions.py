"""HTTP routes: actions (drafts, calendar proposals, tools). All require the signed-in user.

Drafts: hide-in-app only (dismiss/restore). Proposals: confirm needs the one-time token; undo deletes
only that proposal's stored event. Tools: CRUD + reorder.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.actions import drafts, schedule, tools
from api.actions.schedule import ActionError
from api.deps import DB, User
from api.models import Draft, Tool, utcnow
from api.schemas import AddedResult, DraftResult, ItemOut, MessageResult

router = APIRouter(prefix="/api")


class DraftPatch(BaseModel):
    to: str | None = Field(default=None, max_length=320)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=10000)


class ConfirmIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class ReorderIn(BaseModel):
    ids: list[int]


def _draft(db: DB, draft_id: uuid.UUID) -> Draft:
    d = db.get(Draft, draft_id)
    if d is None:
        raise HTTPException(404, "Draft not found")
    return d


@router.get("/drafts", response_model=list[ItemOut])
def list_drafts(db: DB, _user: User) -> list[ItemOut]:
    rows = db.scalars(select(Draft).where(Draft.dismissed_at.is_(None)).order_by(Draft.created_at.desc()).limit(20))
    return [drafts.draft_to_item(d) for d in rows]


@router.get("/drafts/{draft_id}", response_model=DraftResult)
def get_draft(draft_id: uuid.UUID, db: DB, _user: User) -> DraftResult:
    return drafts.draft_result(_draft(db, draft_id))


@router.patch("/drafts/{draft_id}", response_model=DraftResult)
def patch_draft(draft_id: uuid.UUID, body: DraftPatch, db: DB, _user: User) -> DraftResult:
    d = _draft(db, draft_id)
    if body.to is not None:
        d.to_addr = body.to.strip() or None
    if body.subject is not None:
        d.subject = body.subject
    if body.body is not None:
        d.body = body.body
    db.commit()
    return drafts.draft_result(d)


@router.post("/drafts/{draft_id}/dismiss")
def dismiss_draft(draft_id: uuid.UUID, db: DB, _user: User) -> dict[str, bool]:
    _draft(db, draft_id).dismissed_at = utcnow()
    db.commit()
    return {"ok": True}


@router.post("/drafts/{draft_id}/restore")
def restore_draft(draft_id: uuid.UUID, db: DB, _user: User) -> dict[str, bool]:
    _draft(db, draft_id).dismissed_at = None
    db.commit()
    return {"ok": True}


def _run(db: DB, fn: object) -> object:
    try:
        out = fn()  # type: ignore[operator]
    except ActionError as exc:
        db.commit()  # keep e.g. status=failed; nothing else was written
        raise HTTPException(exc.status, exc.text) from exc
    db.commit()
    return out


@router.post("/actions/proposals/{proposal_id}/confirm", response_model=AddedResult)
def confirm_proposal(proposal_id: uuid.UUID, body: ConfirmIn, db: DB, _user: User) -> object:
    return _run(db, lambda: schedule.confirm(db, proposal_id, body.token))


@router.post("/actions/proposals/{proposal_id}/cancel", response_model=MessageResult)
def cancel_proposal(proposal_id: uuid.UUID, db: DB, _user: User) -> object:
    return _run(db, lambda: schedule.cancel(db, proposal_id))


@router.post("/actions/proposals/{proposal_id}/undo", response_model=MessageResult)
def undo_proposal(proposal_id: uuid.UUID, db: DB, _user: User) -> object:
    return _run(db, lambda: schedule.undo(db, proposal_id))


@router.get("/tools", response_model=list[ItemOut])
def get_tools(db: DB, _user: User) -> list[ItemOut]:
    return [tools.tool_to_item(t) for t in tools.list_tools(db)]


@router.post("/tools", response_model=ItemOut)
def add_tool(body: tools.ToolIn, db: DB, _user: User) -> ItemOut:
    t = tools.create_tool(db, body)
    db.commit()
    return tools.tool_to_item(t)


def _tool(db: DB, tool_id: int) -> Tool:
    t = db.get(Tool, tool_id)
    if t is None:
        raise HTTPException(404, "Tool not found")
    return t


@router.patch("/tools/{tool_id}", response_model=ItemOut)
def edit_tool(tool_id: int, body: tools.ToolPatch, db: DB, _user: User) -> ItemOut:
    t = tools.update_tool(db, _tool(db, tool_id), body)
    db.commit()
    return tools.tool_to_item(t)


@router.delete("/tools/{tool_id}")
def delete_tool(tool_id: int, db: DB, _user: User) -> dict[str, bool]:
    # Settings -> Tools "remove": the tool is Shashank's own app-local entry, not external data.
    db.delete(_tool(db, tool_id))
    db.commit()
    return {"ok": True}


@router.post("/tools/reorder", response_model=list[ItemOut])
def reorder_tools(body: ReorderIn, db: DB, _user: User) -> list[ItemOut]:
    tools.reorder(db, body.ids)
    db.commit()
    return [tools.tool_to_item(t) for t in tools.list_tools(db)]
