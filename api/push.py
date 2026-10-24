"""Web Push (VAPID) with an outbox that makes every push send at most once per dedupe_key.

    from api.push import send_push
    send_push(db, dedupe_key=f"reminder:{reminder.id}", title="Due in 1 hour: Case 4 · 5:00 PM",
              body=None, url=f"/today?open={item.id}")

The Notification row and the send happen in the caller's transaction: the unique dedupe_key means
a second call with the same key is a no-op, and the caller's advisory-locked job prevents overlap.
Push text is short and never contains document or email bodies.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Notification, PushSubscription, utcnow

log = logging.getLogger("cos.push")


class PushNotConfigured(RuntimeError):
    pass


def _deliver(sub: PushSubscription, payload: dict[str, str | None]) -> int | None:
    """Send one push. Returns the HTTP status on failure, None on success."""
    from pywebpush import WebPushException, webpush

    s = get_settings()
    if not (s.vapid_private_key and s.vapid_public_key):
        raise PushNotConfigured("VAPID keys missing. Run: python scripts/gen_secrets.py")
    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": sub.keys},
            data=json.dumps(payload),
            vapid_private_key=s.vapid_private_key,
            vapid_claims={"sub": s.vapid_subject},
            ttl=3600,
        )
        return None
    except WebPushException as exc:
        status = exc.response.status_code if exc.response is not None else 0
        log.warning("push failed status=%s", status)
        return status


def send_push(
    db: Session, *, dedupe_key: str, title: str, body: str | None = None, url: str | None = None
) -> bool:
    """Queue + send a push to every subscribed device. Returns False if this key was already used."""
    inserted = db.execute(
        insert(Notification)
        .values(dedupe_key=dedupe_key, title=title, body=body, url=url, created_at=utcnow())
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    ).scalar()
    if inserted is None:
        return False
    note = db.get(Notification, inserted)
    assert note is not None
    subs = list(db.scalars(select(PushSubscription)))
    errors: list[str] = []
    payload = {"title": title, "body": body, "url": url or "/today"}
    for sub in subs:
        try:
            status = _deliver(sub, payload)
        except PushNotConfigured as exc:
            errors.append(str(exc))
            break
        if status in (404, 410):  # subscription expired or unsubscribed
            db.delete(sub)
        elif status is not None:
            errors.append(f"HTTP {status}")
    note.sent_at = utcnow() if not errors and subs else None
    note.error = "; ".join(errors) if errors else (None if subs else "No subscribed devices")
    return True


def send_test_push(db: Session) -> tuple[int, str | None]:
    """Settings → "Send test notification". Returns (devices, error)."""
    key = f"test:{utcnow().isoformat()}"
    send_push(db, dedupe_key=key, title="Test notification", body="Chief of Staff can reach this device.",
              url="/settings")
    note = db.scalars(select(Notification).where(Notification.dedupe_key == key)).one()
    count = len(list(db.scalars(select(PushSubscription))))
    return count, note.error
