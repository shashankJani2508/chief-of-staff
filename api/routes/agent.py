"""HTTP routes: laptop helper ingest/ping (device-token auth) and device token management (User auth).

The helper extracts text on the laptop and sends passages here; raw files never leave the laptop.
Laptop text is real personal data, so it is indexed with personal=True (no LLM/embedding under the
free-tier policy). Device tokens are shown once; only their SHA-256 hash is stored.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.config import get_settings
from api.deps import DB, Device, User, hash_token
from api.find import bm25
from api.find.index import mark_deleted, upsert_document
from api.models import DeviceToken, utcnow
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef, add_unreadable, flag_enabled, record_success

log = logging.getLogger("cos.routes.agent")

router = APIRouter(prefix="/api")


class PassageIn(BaseModel):
    location: str = Field(min_length=1, max_length=300)
    text: str = Field(max_length=20000)
    position: int = Field(ge=0)


class AgentDocIn(BaseModel):
    source_id: str = Field(min_length=1, max_length=512)
    title: str = Field(min_length=1, max_length=500)
    path: str | None = Field(default=None, max_length=2000)
    mime: str | None = Field(default=None, max_length=160)
    modified_at: datetime | None = None
    content_hash: str | None = None  # the helper's own hash; the index recomputes its own
    passages: list[PassageIn] = Field(default_factory=list)


class UnreadableIn(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    reason: str = Field(max_length=200)


class IngestIn(BaseModel):
    documents: list[AgentDocIn] = Field(default_factory=list)
    deleted: list[str] = Field(default_factory=list)
    unreadable: list[UnreadableIn] = Field(default_factory=list)


@router.post("/agent/ingest")
def ingest(body: IngestIn, db: DB, device: Device) -> dict[str, int]:
    if not flag_enabled("laptop"):
        raise HTTPException(status_code=409, detail="The laptop source is turned off")
    total = sum(len(d.passages) for d in body.documents)
    if total > get_settings().agent_max_passages_per_request:
        raise HTTPException(status_code=413, detail="Too many passages in one request")
    for d in body.documents:
        ref = DocumentRef(source_type="laptop", source_id=d.source_id, title=d.title,
                          modified_at=d.modified_at, path=d.path, mime=d.mime)
        passages = [ParsedPassage(location=p.location, text=p.text, position=p.position)
                    for p in sorted(d.passages, key=lambda p: p.position) if p.text.strip()]
        upsert_document(db, ref, passages, personal=True)
    for source_id in body.deleted:
        mark_deleted(db, "laptop", source_id)
    for u in body.unreadable:
        add_unreadable(db, "laptop", u.name, u.reason)
    stats = {"upserted": len(body.documents), "deleted": len(body.deleted), "unreadable": len(body.unreadable)}
    record_success(db, "laptop", stats)
    db.commit()
    bm25.invalidate()
    log.info("agent ingest device=%d docs=%d passages=%d deleted=%d", device.id, len(body.documents),
             total, len(body.deleted))
    return stats


@router.get("/agent/ping")
def ping(device: Device) -> dict[str, Any]:
    return {"ok": True, "device_id": device.id}


class DeviceIn(BaseModel):
    label: str = Field(min_length=1, max_length=120)


@router.post("/devices")
def create_device(body: DeviceIn, db: DB, _: User) -> dict[str, Any]:
    token = secrets.token_urlsafe(32)
    row = DeviceToken(label=body.label.strip(), token_hash=hash_token(token))
    db.add(row)
    db.commit()
    return {"id": row.id, "label": row.label, "token": token}  # shown once, never stored in clear


@router.get("/devices")
def list_devices(db: DB, _: User) -> list[dict[str, Any]]:
    rows = db.scalars(select(DeviceToken).order_by(DeviceToken.created_at.desc())).all()
    return [{"id": r.id, "label": r.label, "created_at": r.created_at, "last_used_at": r.last_used_at,
             "revoked": r.revoked_at is not None} for r in rows]


@router.post("/devices/{device_id}/revoke")
def revoke_device(device_id: int, db: DB, _: User) -> dict[str, bool]:
    row = db.get(DeviceToken, device_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    if row.revoked_at is None:
        row.revoked_at = utcnow()
    db.commit()
    return {"ok": True}
