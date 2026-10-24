"""HTTP routes: Web Push subscriptions (one per device) and "Send test notification".

The browser's p256dh/auth keys are stored encrypted (PushSubscription.keys is EncryptedJSON).
Push to a phone needs HTTPS (a secure context); plain http://<laptop-ip> cannot subscribe.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.deps import DB, User
from api.models import PushSubscription
from api.push import send_test_push

log = logging.getLogger("cos.push")

router = APIRouter()


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=512)
    auth: str = Field(min_length=1, max_length=256)


class SubscribeIn(BaseModel):
    endpoint: str = Field(min_length=8, max_length=2048, pattern=r"^https://")
    keys: PushKeys
    device_label: str | None = Field(default=None, max_length=120)


class UnsubscribeIn(BaseModel):
    endpoint: str = Field(min_length=1, max_length=2048)


def _count(db: Session) -> int:
    return len(list(db.scalars(select(PushSubscription.id))))


@router.get("/api/push/vapid-public-key")
def vapid_public_key() -> dict[str, str | None]:
    return {"vapid_public_key": get_settings().vapid_public_key or None}


@router.post("/api/push/subscribe")
def subscribe(body: SubscribeIn, user: User, db: DB) -> dict[str, Any]:
    row = db.scalars(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)).first()
    if row is None:
        db.add(PushSubscription(endpoint=body.endpoint, keys=body.keys.model_dump(), device_label=body.device_label))
    else:
        row.keys = body.keys.model_dump()
        row.device_label = body.device_label or row.device_label
    db.commit()
    log.info("push subscribed devices=%d", _count(db))
    return {"ok": True, "devices": _count(db)}


@router.post("/api/push/unsubscribe")
def unsubscribe(body: UnsubscribeIn, user: User, db: DB) -> dict[str, Any]:
    row = db.scalars(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)).first()
    if row is not None:
        db.delete(row)
        db.commit()
    return {"ok": True, "devices": _count(db)}


@router.post("/api/push/test")
def test_push(user: User, db: DB) -> dict[str, Any]:
    devices, error = send_test_push(db)
    db.commit()
    return {"devices": devices, "error": error}
