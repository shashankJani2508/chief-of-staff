"""Settings → "Delete all my data": revoke Google, wipe every app table, kill every session.

The login allowlist lives in .env (ALLOWED_EMAIL), so it survives without a table. The session epoch
is stored in `settings`, which is wiped too; writing (old epoch + 1) afterwards keeps it strictly
increasing, so every cookie issued before the wipe is rejected. Nothing outside this app is deleted:
only Google's grant is revoked (best effort).
"""

from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from api import auth_google
from api.deps import session_epoch
from api.google_client import get_token_row
from api.models import Setting

log = logging.getLogger("cos.delete_all")

_KEEP_TABLES = ("alembic_version",)


def app_tables(db: Session) -> list[str]:
    rows = db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
    return sorted(r[0] for r in rows if r[0] not in _KEEP_TABLES)


def delete_all_data(db: Session) -> dict[str, int | bool]:
    old_epoch = session_epoch(db)
    row = get_token_row(db)
    revoked = auth_google.revoke_token(row.refresh_token) if row is not None else False
    tables = app_tables(db)
    if tables:
        db.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
    db.expunge_all()  # loaded rows (e.g. the old session_epoch) no longer exist; avoid identity clashes
    db.add(Setting(key="session_epoch", value=old_epoch + 1))
    db.commit()
    try:
        from api.find import bm25

        bm25.invalidate()
    except ImportError:
        pass
    log.info("delete all done tables=%d revoked=%s", len(tables), revoked)
    return {"tables": len(tables), "revoked": revoked}
