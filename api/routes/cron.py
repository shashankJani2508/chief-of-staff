"""GET/POST /api/cron/tick: the serverless scheduler entry point (see api/cron.py).

Auth: header `Authorization: Bearer <CRON_SECRET>`, compared in constant time. No session cookie is
needed or accepted. An empty CRON_SECRET disables the endpoint (always 401).
`?interval_jobs=false` runs only reminders + the daily brief. `?force=sync_gmail,sync_nexus_courses` runs
those interval jobs now even if their interval has not passed.
"""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from starlette.concurrency import run_in_threadpool

from api.config import get_settings

router = APIRouter(prefix="/api/cron", tags=["cron"])


def _authorised(header: str | None) -> bool:
    secret = get_settings().cron_secret
    if not secret or not header:
        return False
    return hmac.compare_digest(header.encode(), f"Bearer {secret}".encode())


@router.api_route("/tick", methods=["GET", "POST"])
async def tick(interval_jobs: bool = True, force: str = "",
               authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not _authorised(authorization):
        raise HTTPException(status_code=401, detail="Unauthorized")
    from api.cron import tick as run_tick

    names = frozenset(n.strip() for n in force.split(",") if n.strip())
    return await run_in_threadpool(lambda: run_tick(interval_jobs=interval_jobs, force=names))
