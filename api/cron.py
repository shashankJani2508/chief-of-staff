"""Serverless scheduler: one "tick" that an external timer (cron-job.org) calls every 5 minutes.

Vercel Hobby cron jobs run at most once a day, so in serverless mode (SCHEDULER_ENABLED=false) the jobs
registered with @job (api/scheduler.py REGISTRY) are driven from here instead of APScheduler:

- `reminders` runs on every tick.
- `daily_brief` runs when IST time is at or after BRIEF_HOUR_IST:BRIEF_MINUTE_IST and today's row in
  `briefs` has not been sent yet (send_daily_brief itself is idempotent too).
- Every other interval job (`minutes=N`) runs only when N minutes have passed since its last heartbeat,
  most overdue first, and only while the tick is inside its time budget (CRON_TIME_BUDGET_S). Jobs that
  do not fit are reported as "deferred" and run on a later tick. `?interval_jobs=false` skips them all,
  for a reminders-only timer that always answers well inside cron-job.org's 30 s limit.
- Other cron-style jobs (none today) run once a day after their IST hour:minute, gated by heartbeat.

Every job still goes through scheduler.run_job, i.e. its own transaction + advisory lock, so overlapping
ticks (or a tick overlapping a slow previous one) never run the same job twice at once.
The summary holds job ids and counts only.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select

from api import scheduler
from api.config import get_settings
from api.db import session_scope
from api.models import Setting, Source
from api.remind.clock import IST, now_utc

log = logging.getLogger("cos.cron")

ALWAYS = "reminders"
BRIEF = "daily_brief"
# A tick every 5 minutes arrives a little early or late; without slack a 15-minute job would slip to 20.
INTERVAL_SLACK = timedelta(seconds=60)


def _last_runs() -> dict[str, datetime]:
    with session_scope() as db:
        row = db.get(Setting, "scheduler_heartbeat")
        jobs = dict((row.value or {}).get("jobs", {})) if row else {}
    out: dict[str, datetime] = {}
    for job_id, info in jobs.items():
        try:
            out[job_id] = datetime.fromisoformat(str(info["at"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _scheduled_today(spec: scheduler.JobSpec, now: datetime) -> datetime | None:
    """Today's IST run time for an hour/minute cron job, in UTC; None for crons we can't read."""
    cron = spec.cron or {}
    try:
        hour, minute = int(cron.get("hour", 0)), int(cron.get("minute", 0))
    except (TypeError, ValueError):
        return None
    if set(cron) - {"hour", "minute"}:
        return None
    local = now.astimezone(IST)
    return local.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(now.tzinfo)


def _unfinished_sync_jobs() -> set[str]:
    """Job ids (sync_<source>) whose last run stopped early and still has documents left to index."""
    with session_scope() as db:
        jobs = {f"sync_{s.type}" for s in db.scalars(select(Source).where(Source.enabled))
                if (s.stats or {}).get("partial")}
        flag = db.get(Setting, "nexus_content_partial")
        if flag is not None and flag.value is True:
            jobs.add("sync_nexus_content")
        flag = db.get(Setting, "nexus_courses_partial")
        if flag is not None and flag.value is True:
            jobs.add("sync_nexus_courses")
        flag = db.get(Setting, "search_index_partial")
        if flag is not None and flag.value is True:
            jobs.add("reindex_search")
        return jobs


def brief_due(now: datetime) -> bool:
    """True when it is past the brief time (IST) and today's brief has not been sent."""
    from api.models import Brief

    s = get_settings()
    local = now.astimezone(IST)
    if (local.hour, local.minute) < (s.brief_hour_ist, s.brief_minute_ist):
        return False
    with session_scope() as db:
        sent = db.scalars(
            select(Brief.id).where(Brief.brief_date == local.date(), Brief.sent_at.is_not(None))
        ).first()
    return sent is None


def tick(*, now: datetime | None = None, budget_s: float | None = None, interval_jobs: bool = True,
         force: frozenset[str] = frozenset(), clock: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    """Run what is due. interval_jobs=False runs only reminders + the brief (always fast).

    `force` names interval jobs (e.g. "sync_gmail") that run now even if their interval has not passed;
    unknown names are ignored. The caller is the authenticated timer endpoint only."""
    import api.features  # noqa: F401  (registers every job)

    now = now or now_utc()
    budget = get_settings().cron_time_budget_s if budget_s is None else budget_s
    started = clock()
    ran: list[str] = []
    locked: list[str] = []
    deferred: list[str] = []

    def run(job_id: str) -> None:
        (ran if scheduler.run_job(job_id) else locked).append(job_id)

    if ALWAYS in scheduler.REGISTRY:
        run(ALWAYS)
    if BRIEF in scheduler.REGISTRY and brief_due(now):
        run(BRIEF)

    last = _last_runs() if interval_jobs else {}
    unfinished = _unfinished_sync_jobs() if interval_jobs else set()
    due: list[tuple[datetime, str]] = []
    never = datetime.min.replace(tzinfo=now.tzinfo)
    for spec in scheduler.REGISTRY.values() if interval_jobs else ():
        if spec.id in (ALWAYS, BRIEF):
            continue
        prev = last.get(spec.id)
        if spec.id in unfinished or spec.id in force:  # unfinished syncs continue right away; forced ones on request
            due.append((never, spec.id))
        elif spec.minutes is not None:
            if prev is None or now - prev >= timedelta(minutes=spec.minutes) - INTERVAL_SLACK:
                due.append((prev or never, spec.id))
        else:
            at = _scheduled_today(spec, now)
            if at is not None and now >= at and (prev is None or prev < at):
                due.append((prev or never, spec.id))
    for _, job_id in sorted(due):  # most overdue (or never run) first
        if clock() - started >= budget:
            deferred.append(job_id)
            continue
        run(job_id)

    summary = {
        "ran": ran,
        "locked": locked,
        "deferred": deferred,
        "counts": {"ran": len(ran), "locked": len(locked), "deferred": len(deferred)},
        "ms": int((clock() - started) * 1000),
    }
    log.info("cron tick ran=%s locked=%s deferred=%s ms=%d", ran, locked, deferred, summary["ms"])
    return summary
