"""Serverless (Vercel) mode: /api/cron/tick auth + gating, lazy startup, no APScheduler, deploy config."""

from __future__ import annotations

import json
import tomllib
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session

from api import scheduler
from api.config import REPO_ROOT, Settings, get_settings
from api.models import Brief, Setting
from api.remind.clock import ist_at

TICK = "/api/cron/tick"
SECRET = "test-cron-secret-123"
DAY = date(2026, 10, 27)


def _noop(db: Session) -> None:
    return None


@pytest.fixture
def cron_secret(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("CRON_SECRET", SECRET)
    get_settings.cache_clear()
    yield SECRET
    monkeypatch.delenv("CRON_SECRET")
    get_settings.cache_clear()


@pytest.fixture
def fake_jobs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A small controlled REGISTRY; run_job only records the call."""
    calls: list[str] = []
    registry = {
        "reminders": scheduler.JobSpec("reminders", _noop, minutes=5),
        "daily_brief": scheduler.JobSpec("daily_brief", _noop, cron={"hour": 8, "minute": 0}),
        "sync_fast": scheduler.JobSpec("sync_fast", _noop, minutes=15),
        "sync_slow": scheduler.JobSpec("sync_slow", _noop, minutes=60),
    }
    monkeypatch.setattr(scheduler, "REGISTRY", registry)

    def fake_run(job_id: str) -> bool:
        calls.append(job_id)
        return True

    monkeypatch.setattr(scheduler, "run_job", fake_run)
    return calls


def _heartbeats(db: Session, **ago_minutes: float) -> None:
    now = ist_at(DAY, 7, 0)
    jobs = {k: {"at": (now - timedelta(minutes=m)).isoformat(), "ok": True, "error": None}
            for k, m in ago_minutes.items()}
    db.add(Setting(key="scheduler_heartbeat", value={"jobs": jobs}))
    db.commit()


# ---------- auth ----------

def test_tick_rejects_missing_and_wrong_secret(client: Any, cron_secret: str, fake_jobs: list[str]) -> None:
    assert client.get(TICK).status_code == 401
    assert client.post(TICK).status_code == 401
    assert client.get(TICK, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get(TICK, headers={"Authorization": SECRET}).status_code == 401  # no "Bearer "
    assert fake_jobs == []


def test_tick_rejects_everything_when_secret_unset(client: Any, fake_jobs: list[str]) -> None:
    assert get_settings().cron_secret == ""
    assert client.get(TICK, headers={"Authorization": "Bearer "}).status_code == 401
    assert client.post(TICK, headers={"Authorization": "Bearer"}).status_code == 401
    assert fake_jobs == []


def test_tick_accepts_get_and_post_and_returns_ids_only(client: Any, cron_secret: str, fake_jobs: list[str]) -> None:
    for method in (client.get, client.post):
        r = method(TICK, headers={"Authorization": f"Bearer {SECRET}"})
        assert r.status_code == 200
        body = r.json()
        assert set(body) == {"ran", "locked", "deferred", "counts", "ms"}
        assert "reminders" in body["ran"]


# ---------- gating ----------

def test_reminders_run_on_every_tick(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    now = ist_at(DAY, 7, 0)
    _heartbeats(db, reminders=0.1, sync_fast=1, sync_slow=1)
    tick(now=now)
    tick(now=now + timedelta(seconds=30))
    assert fake_jobs == ["reminders", "reminders"]


def test_interval_jobs_run_only_when_due(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    now = ist_at(DAY, 7, 0)
    _heartbeats(db, sync_fast=16, sync_slow=30)  # fast is due, slow is not (60 min)
    out = tick(now=now)
    assert out["ran"] == ["reminders", "sync_fast"]
    fake_jobs.clear()
    tick(now=now + timedelta(minutes=31))  # heartbeat unchanged (fake run_job): now slow is due too
    assert fake_jobs == ["reminders", "sync_slow", "sync_fast"]  # most overdue first


def test_force_runs_a_named_job_even_when_not_due(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    now = ist_at(DAY, 7, 0)
    _heartbeats(db, sync_fast=1, sync_slow=1)  # neither is due
    assert tick(now=now)["ran"] == ["reminders"]
    fake_jobs.clear()
    out = tick(now=now, force=frozenset({"sync_slow", "no_such_job"}))  # unknown names are ignored
    assert out["ran"] == ["reminders", "sync_slow"]


def test_force_query_needs_the_secret_and_names_jobs(client: Any, cron_secret: str, fake_jobs: list[str]) -> None:
    assert client.post("/api/cron/tick?force=sync_slow").status_code == 401
    ok = client.post("/api/cron/tick?force=sync_slow", headers={"Authorization": f"Bearer {cron_secret}"})
    assert ok.status_code == 200 and "sync_slow" in ok.json()["ran"]


def test_migrate_needs_the_secret_and_is_idempotent(client: Any, cron_secret: str) -> None:
    assert client.post("/api/cron/migrate").status_code == 401
    assert client.post("/api/cron/migrate", headers={"Authorization": "Bearer wrong"}).status_code == 401
    for _ in range(2):  # already at head in the test database: a no-op that reports head
        r = client.post("/api/cron/migrate", headers={"Authorization": f"Bearer {cron_secret}"})
        assert r.status_code == 200 and r.json()["revision"] == r.json()["head"]


def test_reminders_only_mode_skips_interval_jobs(client: Any, cron_secret: str, fake_jobs: list[str]) -> None:
    r = client.post(TICK + "?interval_jobs=false", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200
    assert set(fake_jobs) <= {"reminders", "daily_brief"} and "reminders" in fake_jobs


def test_interval_slack_absorbs_tick_jitter(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    _heartbeats(db, sync_fast=14.5, sync_slow=10)
    tick(now=ist_at(DAY, 7, 0))
    assert "sync_fast" in fake_jobs  # 14.5 min >= 15 min - 60 s slack


def test_never_run_jobs_are_due(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    tick(now=ist_at(DAY, 7, 0))
    assert fake_jobs == ["reminders", "sync_fast", "sync_slow"]


def test_time_budget_defers_remaining_jobs(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    ticks = iter([0.0, 0.0, 30.0, 30.0, 30.0, 30.0])
    out = tick(now=ist_at(DAY, 7, 0), budget_s=20, clock=lambda: next(ticks))
    assert out["ran"] == ["reminders", "sync_fast"]
    assert out["deferred"] == ["sync_slow"]
    assert out["counts"] == {"ran": 2, "locked": 0, "deferred": 1}


def test_locked_jobs_reported(db: Session, monkeypatch: pytest.MonkeyPatch, fake_jobs: list[str]) -> None:
    from api.cron import tick

    monkeypatch.setattr(scheduler, "run_job", lambda job_id: job_id != "sync_slow")
    out = tick(now=ist_at(DAY, 7, 0))
    assert out["locked"] == ["sync_slow"]


def test_brief_not_before_brief_time_ist(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    _heartbeats(db, sync_fast=1, sync_slow=1)
    tick(now=ist_at(DAY, 7, 59))  # 07:59 IST = 02:29 UTC
    assert "daily_brief" not in fake_jobs


def test_brief_at_or_after_brief_time_until_sent(db: Session, fake_jobs: list[str]) -> None:
    from api.cron import tick

    _heartbeats(db, sync_fast=1, sync_slow=1)
    tick(now=ist_at(DAY, 8, 0))
    tick(now=ist_at(DAY, 8, 5))
    assert fake_jobs.count("daily_brief") == 2  # fake job never marks it sent, so it keeps trying
    fake_jobs.clear()
    db.add(Brief(brief_date=DAY, content={"summary": "x", "sections": []}, sent_at=ist_at(DAY, 8, 0)))
    db.commit()
    tick(now=ist_at(DAY, 8, 10))
    assert "daily_brief" not in fake_jobs


def test_brief_uses_ist_date_not_utc_date(db: Session, fake_jobs: list[str]) -> None:
    """23:00 IST on the day before has a different IST date; yesterday's sent brief must not block today."""
    from api.cron import tick

    _heartbeats(db, sync_fast=1, sync_slow=1)
    db.add(Brief(brief_date=DAY - timedelta(days=1), content={"summary": "x", "sections": []},
                 sent_at=ist_at(DAY - timedelta(days=1), 8, 0)))
    db.commit()
    tick(now=ist_at(DAY, 9, 0))
    assert "daily_brief" in fake_jobs


def test_real_tick_runs_reminders_and_writes_heartbeat(db: Session, client: Any, cron_secret: str,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """End to end with the real registry. Every source flag is forced off, so no sync can reach a live API."""
    for name in ("GMAIL", "DRIVE", "CALENDAR", "KEEP", "NEXUS", "GRANOLA", "LAPTOP"):
        monkeypatch.setenv(f"SOURCE_{name}_ENABLED", "false")
    get_settings.cache_clear()
    r = client.post(TICK, headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200
    body = r.json()
    assert body["ran"][0] == "reminders"
    db.expire_all()
    hb = db.get(Setting, "scheduler_heartbeat")
    assert hb is not None and hb.value["jobs"]["reminders"]["ok"] is True
    # A second tick straight away: interval jobs are not due again.
    again = client.post(TICK, headers={"Authorization": f"Bearer {SECRET}"}).json()
    assert again["ran"] == ["reminders"] or set(again["ran"]) <= {"reminders", "daily_brief"}


# ---------- serverless startup ----------

def test_no_apscheduler_and_lazy_startup_when_disabled(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    import api.main as main
    from api import startup

    serverless = Settings(app_env="development", scheduler_enabled=False, database_url="embedded")
    monkeypatch.setattr(main, "get_settings", lambda: serverless)
    monkeypatch.setattr(scheduler, "get_settings", lambda: serverless)
    calls: list[str] = []
    monkeypatch.setattr(startup, "HOOKS", [("probe", lambda _db: calls.append("probe"))])
    monkeypatch.setattr(startup, "session_scope", _dummy_scope)
    startup.reset_started()
    try:
        with TestClient(main.create_app()) as c:
            assert scheduler._scheduler is None
            assert calls == []  # nothing ran at boot/import
            assert c.get("/health").status_code == 200
            assert c.get("/health").status_code == 200
            assert calls == ["probe"]  # once per process, on the first request
        scheduler.start()  # even a direct call does nothing when disabled
        assert scheduler._scheduler is None
    finally:
        startup.reset_started()


class _dummy_scope:  # noqa: N801  (stands in for the session_scope context manager)
    def __enter__(self) -> None:
        return None

    def __exit__(self, *exc: object) -> None:
        return None


def test_ensure_started_survives_failing_hook(monkeypatch: pytest.MonkeyPatch) -> None:
    from api import startup

    def boom(_db: Session) -> None:
        raise RuntimeError("db down")

    ran: list[str] = []
    monkeypatch.setattr(startup, "HOOKS", [("boom", boom), ("ok", lambda _db: ran.append("ok"))])
    monkeypatch.setattr(startup, "session_scope", _dummy_scope)
    startup.reset_started()
    try:
        assert startup.ensure_started() is True
        assert startup.ensure_started() is False
        assert ran == ["ok"]
    finally:
        startup.reset_started()


def test_null_pool_in_serverless_mode() -> None:
    assert Settings(scheduler_enabled=False).db_null_pool is True
    assert Settings(scheduler_enabled=True).db_null_pool is False
    assert Settings(scheduler_enabled=True, db_pool="null").db_null_pool is True
    assert Settings(scheduler_enabled=False, db_pool="queue").db_null_pool is False


def test_neon_url_keeps_ssl_params() -> None:
    from api.db import _normalise

    url = "postgresql://u:p@ep-x-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    assert _normalise(url) == (
        "postgresql+psycopg://u:p@ep-x-pooler.ap-southeast-1.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )


# ---------- deploy config ----------

def _requirement_lines(path: Path) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            out.append(line)
    return out


def test_pyproject_dependencies_match_api_requirements() -> None:
    """Vercel installs from the root pyproject.toml; it must list exactly api/requirements.txt."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert sorted(deps) == sorted(_requirement_lines(REPO_ROOT / "api" / "requirements.txt"))
    assert not any(d.lower().startswith(("pgserver", "pytest", "ruff", "mypy")) for d in deps)
    assert data["tool"]["vercel"]["entrypoint"] == "app:app"


def test_vercel_entrypoint_and_config() -> None:
    entry = (REPO_ROOT / "app.py").read_text(encoding="utf-8")
    assert "from api.main import app" in entry
    cfg = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
    fn = cfg["functions"]["app.py"]
    assert fn["maxDuration"] <= 300  # Hobby maximum
    for part in ("web/", "agent/", "api/tests/", "docs/", ".pgdata", "tools/", "node_modules"):
        assert part in fn["excludeFiles"]
    ignore = (REPO_ROOT / ".vercelignore").read_text(encoding="utf-8").splitlines()
    assert ignore[0].strip() == "/*"  # allowlist: .env, web/, agent/ ... are never uploaded
    allowed = {line.strip() for line in ignore if line.startswith("!")}
    assert allowed == {"!app.py", "!api", "!pyproject.toml", "!vercel.json", "!.python-version"}
    assert (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"


# ---------- scripts/deploy_check.py ----------

def _deploy_check() -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location("deploy_check", REPO_ROOT / "scripts" / "deploy_check.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_deploy_check_names_missing_vars_without_values(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dc = _deploy_check()
    api_env = tmp_path / "api.env"
    api_env.write_text('APP_ENV=production\nSESSION_SECRET="s3cr3t-value-xyz"\nDATABASE_URL=embedded\n'
                       "SCHEDULER_ENABLED=true\nDEV_LOGIN=true\n", encoding="utf-8")
    web_env = tmp_path / "web.env"
    web_env.write_text("API_ORIGIN=http://localhost:8000/\n", encoding="utf-8")
    assert dc.main(["--api-env", str(api_env), "--web-env", str(web_env)]) == 1
    out = capsys.readouterr().out
    assert "missing: CRON_SECRET" in out and "missing: DATA_ENCRYPTION_KEY" in out
    assert "SCHEDULER_ENABLED must be false" in out and "DEV_LOGIN must not be true" in out
    assert "DATABASE_URL must be the Neon URL" in out and "API_ORIGIN must start with https://" in out
    assert "s3cr3t-value-xyz" not in out and "localhost" not in out


def test_deploy_check_passes_complete_config(tmp_path: Path) -> None:
    dc = _deploy_check()
    values = {n: "x" * 40 for n in dc.API_REQUIRED}
    values.update(APP_ENV="production", APP_BASE_URL="https://cos-web.vercel.app", SCHEDULER_ENABLED="false",
                  DATABASE_URL="postgresql://u:p@ep-x-pooler.neon.tech/db?sslmode=require")
    api_env = tmp_path / "api.env"
    api_env.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    web_env = tmp_path / "web.env"
    web_env.write_text("API_ORIGIN=https://cos-api.vercel.app\n", encoding="utf-8")
    assert dc.main(["--api-env", str(api_env), "--web-env", str(web_env)]) == 0


def test_deploy_check_names_only_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dc = _deploy_check()
    names = tmp_path / "names.txt"
    names.write_text("> Environment Variables found for x/cos-api\n name value environments\n"
                     + "".join(f" {n}  Encrypted  Production  1d ago\n" for n in dc.API_REQUIRED if n != "CRON_SECRET"),
                     encoding="utf-8")
    web = tmp_path / "web.txt"
    web.write_text(" API_ORIGIN  Encrypted  Production\n", encoding="utf-8")
    assert dc.main(["--api-names", str(names), "--web-names", str(web)]) == 1
    out = capsys.readouterr().out
    assert "missing: CRON_SECRET" in out and out.count("missing:") == 1
