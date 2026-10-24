"""HTTP routes: Settings status (sources, scheduler, AI, notifications) and "Delete all my data".

Each source is one line (name + one status word); last sync, errors, counts and the "Couldn't read"
list live in its description. Never returns keys or secrets.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.dates import fmt_datetime
from api.delete_all import delete_all_data
from api.deps import DB, User, clear_session_cookie
from api.google_client import get_token_row
from api.items_service import SOURCE_LABELS
from api.models import SOURCE_TYPES, PushSubscription, Setting, Source
from api.schemas import DescField, Description, ItemAction, ItemOut
from api.sources.base import ensure_source_rows, flag_enabled
from api.startup import startup_hook

router = APIRouter()

_GOOGLE_SOURCES = ("gmail", "drive", "calendar", "keep")


@startup_hook("ensure_sources")
def _ensure_sources(db: Session) -> None:
    ensure_source_rows(db)


import api.dev.fixtures_core  # noqa: E402,F401  (registers the core dev-fixture startup hook after ensure_sources)


def _status_word(source_type: str, row: Source | None, enabled: bool, google_connected: bool) -> str:
    if not enabled:
        return "Off"
    if source_type in _GOOGLE_SOURCES and not google_connected:
        return "Needs setup"
    if row is not None and (row.consecutive_failures or 0) > 0:
        return "Failing"
    return "On"


def source_to_out(source_type: str, row: Source | None, google_connected: bool) -> ItemOut:
    enabled = row.enabled if row is not None else flag_enabled(source_type)
    word = _status_word(source_type, row, enabled, google_connected)
    fields = [DescField(label="Enabled", value="Yes" if enabled else "No")]
    note: str | None = None
    actions: list[ItemAction] = []
    if row is not None:
        fields.append(DescField(
            label="Last sync", value=fmt_datetime(row.last_sync_at) if row.last_sync_at else "Never"))
        fields.append(DescField(
            label="Last success", value=fmt_datetime(row.last_success_at) if row.last_success_at else "Never"))
        fields.append(DescField(label="Failures in a row", value=str(row.consecutive_failures or 0)))
        if row.last_error:
            at = f" at {fmt_datetime(row.last_error_at)}" if row.last_error_at else ""
            fields.append(DescField(label="Last error", value=f"{row.last_error}{at}"))
        for key, value in sorted((row.stats or {}).items()):
            if isinstance(value, int | float | str) and not isinstance(value, bool):
                fields.append(DescField(label=str(key).replace("_", " ").capitalize(), value=str(value)))
        for u in (row.unreadable or [])[-20:]:
            fields.append(DescField(label="Couldn't read", value=f"{u.get('name', '?')} ({u.get('reason', '')})"))
        note = row.status_note
    if word == "Needs setup":
        note = note or "Connect Google in Settings to use this source."
    if enabled:
        actions.append(ItemAction(label="Sync now", post=f"/api/sources/{source_type}/sync"))
    return ItemOut(
        id=f"source_{source_type}", kind="source", title=SOURCE_LABELS.get(source_type, source_type),
        meta=word, description=Description(fields=fields, note=note, actions=actions),
    )


def _scheduler_status(db: Session) -> dict[str, Any]:
    row = db.get(Setting, "scheduler_heartbeat")
    value = dict(row.value or {}) if row else {}
    return {
        "enabled": get_settings().scheduler_enabled,
        "last_run_at": value.get("last_run_at"),
        "jobs": value.get("jobs", {}),
    }


def _ai_status() -> dict[str, Any]:
    s = get_settings()
    return {
        "provider": s.llm_provider,
        "policy": s.gemini_data_policy,
        "fast_model": s.llm_model_fast,
        "smart_model": s.llm_model_smart,
        "embedding_provider": s.embeddings_provider,
        "embedding_model": s.embedding_model,
        "personal_data_allowed": s.personal_data_to_llm_allowed,
        "keys_configured": bool(s.gemini_keys),
    }


@router.get("/api/settings/status")
def status(user: User, db: DB) -> dict[str, Any]:
    token = get_token_row(db)
    rows = {r.type: r for r in db.scalars(select(Source))}
    subs = list(db.scalars(select(PushSubscription)))
    s = get_settings()
    return {
        "sources": [source_to_out(t, rows.get(t), token is not None).model_dump(mode="json") for t in SOURCE_TYPES],
        "scheduler": _scheduler_status(db),
        "ai": _ai_status(),
        "push": {
            "vapid_public_key": s.vapid_public_key or None,
            "devices": len(subs),
            "device_labels": [p.device_label or "Device" for p in subs],
        },
        "google": {
            "connected": token is not None,
            "account_email": token.account_email if token else None,
            "scopes": list(token.scopes or []) if token else [],
        },
    }


class DeleteAllIn(BaseModel):
    confirm: str = ""


@router.post("/api/settings/delete-all")
def delete_all(body: DeleteAllIn, user: User, db: DB) -> JSONResponse:
    if body.confirm != "DELETE":
        raise HTTPException(status_code=400, detail='Type DELETE to confirm.')
    delete_all_data(db)
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp)
    return resp
