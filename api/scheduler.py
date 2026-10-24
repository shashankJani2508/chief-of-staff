"""In-process scheduler (APScheduler 3.x) with a PostgreSQL advisory lock per job run.

Features register jobs at import time:

    from api.scheduler import job

    @job("reminders", minutes=5)
    def check_reminders(db: Session) -> None: ...

    @job("daily_brief", cron={"hour": 8, "minute": 0})   # cron fields are in Asia/Kolkata
    def send_brief(db: Session) -> None: ...

Each run opens its own transaction and takes `pg_try_advisory_xact_lock(<stable hash of job id>)`;
if another process (or an overlapping run) holds it, the run is skipped. Jobs must ALSO be idempotent
on their own (unique constraints / status columns), because the lock is per run, not per item.
A heartbeat is written to settings["scheduler_heartbeat"] after every run so Settings and the
monitoring job can tell when the scheduler has stopped.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from api.config import TIMEZONE, get_settings
from api.db import session_scope, try_advisory_xact_lock
from api.models import Setting, utcnow

log = logging.getLogger("cos.scheduler")

JobFn = Callable[[Session], Any]


@dataclass
class JobSpec:
    id: str
    fn: JobFn
    minutes: int | None = None
    cron: dict[str, Any] | None = None
    run_on_start: bool = False
    kwargs: dict[str, Any] = field(default_factory=dict)


REGISTRY: dict[str, JobSpec] = {}


def job(
    job_id: str, *, minutes: int | None = None, cron: dict[str, Any] | None = None,
    run_on_start: bool = False,
) -> Callable[[JobFn], JobFn]:
    if (minutes is None) == (cron is None):
        raise ValueError("give exactly one of minutes= or cron=")

    def deco(fn: JobFn) -> JobFn:
        REGISTRY[job_id] = JobSpec(job_id, fn, minutes, cron, run_on_start)
        return fn

    return deco


def lock_key(job_id: str) -> int:
    return int.from_bytes(hashlib.sha256(job_id.encode()).digest()[:8], "big", signed=True)


def run_job(job_id: str) -> bool:
    """Run one job under its advisory lock. Returns False if skipped because the lock was held."""
    spec = REGISTRY[job_id]
    try:
        with session_scope() as db:
            if not try_advisory_xact_lock(db, lock_key(job_id)):
                log.info("job skipped (locked) id=%s", job_id)
                return False
            spec.fn(db)
            _heartbeat(db, job_id, ok=True)
        return True
    except Exception as exc:  # one failing job never stops the scheduler
        log.exception("job failed id=%s type=%s", job_id, type(exc).__name__)
        try:
            with session_scope() as db:
                _heartbeat(db, job_id, ok=False, error=type(exc).__name__)
        except Exception:
            log.exception("could not record job failure id=%s", job_id)
        return True


def _heartbeat(db: Session, job_id: str, ok: bool, error: str | None = None) -> None:
    row = db.get(Setting, "scheduler_heartbeat")
    value = dict(row.value or {}) if row else {}
    value["last_run_at"] = utcnow().isoformat()
    jobs = dict(value.get("jobs", {}))
    jobs[job_id] = {"at": utcnow().isoformat(), "ok": ok, "error": error}
    value["jobs"] = jobs
    if row:
        row.value = value
    else:
        db.add(Setting(key="scheduler_heartbeat", value=value))


_scheduler: Any = None


def start() -> None:
    """Start the background scheduler (called from the FastAPI lifespan when SCHEDULER_ENABLED)."""
    global _scheduler
    if _scheduler is not None or not get_settings().scheduler_enabled:
        return
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler(timezone=TIMEZONE, job_defaults={"coalesce": True, "max_instances": 1})
    for spec in REGISTRY.values():
        if spec.minutes is not None:
            sched.add_job(run_job, "interval", minutes=spec.minutes, args=[spec.id], id=spec.id)
        else:
            sched.add_job(run_job, "cron", args=[spec.id], id=spec.id, **(spec.cron or {}))
        if spec.run_on_start:
            sched.add_job(run_job, args=[spec.id], id=f"{spec.id}:startup")
    sched.start()
    _scheduler = sched
    log.info("scheduler started jobs=%s", sorted(REGISTRY))


def stop() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
