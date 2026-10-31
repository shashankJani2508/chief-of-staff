# Progress

## Free deployment prep: Vercel Hobby + Neon Free + cron-job.org (25 Oct 2026, not deployed)

**Built**: serverless mode (`SCHEDULER_ENABLED=false` → no APScheduler, startup hooks lazily on the first
request per cold start); `GET/POST /api/cron/tick` (Bearer `CRON_SECRET`, reminders every call, brief after
08:00 IST until sent, other jobs by interval since last heartbeat, 20 s time box, `?interval_jobs=false`);
NullPool on serverless; Vercel entrypoint `app.py`, `vercel.json`, `.vercelignore` allowlist, `.python-version`,
runtime deps in `pyproject.toml` (= `api/requirements.txt`, test-enforced); `scripts/deploy_check.py`;
`web/next.config.ts` fails Vercel builds without an https `API_ORIGIN`. Steps: `docs/DEPLOY.md`.
**Tests**: ruff, mypy, `alembic check` clean; pytest 221 passed with `SOURCE_GMAIL/DRIVE/CALENDAR_ENABLED=false`
(the local `.env` turns Gmail on, which makes the older `test_settings_status_shape` fail; not caused by this change).
**Decision needed**: a 5-minute timer keeps Neon Free awake 24/7 (~186 of 100 CU-hours/month). See
`docs/DEPLOY.md` "Read this first".
**UNVERIFIED / known issues**: listed at the end of `docs/DEPLOY.md` (per-instance BM25 staleness, 300 s cap
on first big syncs, cron-job.org 30 s timeout).
**Next**: Shashank picks the timer/plan option, then follows `docs/DEPLOY.md` steps 1–11 (PROMPT 6).

## PROMPT 0–5: prototype build in progress (24 Oct 2026)

**What is being built (in parallel, one owner per module; see `docs/ARCHITECTURE.md`)**
- Foundation (committed): config, app-level encryption, models + migrations 0001–0005, LLM/embeddings layer,
  scheduler, push, shared contracts, test harness.
- core-api: Google sign-in (allowlist), items dismiss/restore, Settings status, push, "Delete all my data", dev fixtures.
- router: one command box, intent table, slash commands, IST date parsing (`api/dates.py`), router eval.
- find: parsers, index (blind keyword index in PostgreSQL + BM25 on candidates + pgvector + RRF), per-file AI description, evidence-gated answers, laptop-helper ingest, FIND eval.
- remind: Today sections, tasks, reminders at T−60, 08:00 IST brief (+ Monday "Week ahead"), Nexus/Calendar adapters (behind flags).
- revise: course/term and interview packs.
- actions: drafts (never sent), calendar proposals with Confirm/Undo, Tools tab.
- helper: `agent/` laptop folder indexer. web: Next.js PWA (Today · Find · Revise · Tools, Settings icon).
- docs: `REQUIREMENTS.md`, `GOOGLE_SETUP.md`, `SECURITY.md`, `SUBMISSION.md`, this file.

**How to run**: see `README.md` (`scripts\setup.ps1` once, then `scripts\dev.cmd`; open http://localhost:3000).
Development uses `DEV_LOGIN=true` and labelled fixtures (`FIXTURES=true`).

**Decisions recorded**: Android phone (OPPO Reno 12 5G); Gemini API with `GEMINI_DATA_POLICY=fixtures_only` (free-tier
event keys); embedded Postgres locally, Neon later; PWA only, no Telegram; Internal vs External OAuth still unknown (Q4).
Full table: `docs/REQUIREMENTS.md`.

**Test results**: to be filled by the lead after integration.

**UNVERIFIED (to be completed by the lead after integration)**
- Google Cloud console menu names not shown in the official guides (New Project, Organization field, APIs & Services → Library),
  the client-secret display step, the "AI-powered agent" client option, the unverified-app warning wording (`docs/GOOGLE_SETUP.md`).
- Gemini paid-tier log retention period; Neon point-in-time restore window (`docs/SECURITY.md`).
- Nexus access method (Q1), Granola API (Q8), Keep availability (Q9): adapters disabled.
- (builders' UNVERIFIED items to be added here)

**Known issues**: External OAuth app in Testing loses Google access every 7 days (re-connect in Settings).
Key-rotation re-encryption job not written. Push to the phone needs HTTPS (PROMPT 6 or a tunnel).

**Open questions**: Q1, Q5–Q14 (see `docs/REQUIREMENTS.md`).

**Next**: integrate and test the prototype end to end with fixtures; then Google Cloud setup (`docs/GOOGLE_SETUP.md`),
answers to Q1/Q5–Q10/Q12, and PROMPT 6 (go live) once hosting (Q13) is approved.

## Update: fast keyword search (blind index)

Cold Find was ~20 s because the in-memory BM25 index was rebuilt from all passages on every cold instance. Now
`passages.tsv` (keyed-hash lexemes, migration 0008) + `fts.py` answer from PostgreSQL; nothing is built at start-up.
Backfill: the `reindex_search` job (flag `search_index_partial`) after deploying; `docs/SECURITY.md` explains the
blind index. Tests: `api/tests/test_find_fts_*.py` (benchmark: `COS_BENCH=1 pytest api/tests/test_find_fts_bench.py -s`).
UNVERIFIED: behaviour and timing on Neon (measured only on the embedded Postgres).
