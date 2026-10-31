# Deploy for free: Vercel Hobby (2 projects) + Neon Free + cron-job.org

Status (25 Oct 2026): **prepared, not deployed.** No Vercel project, database or cron job has been created.
Code, config and tests are in the repo; every step below is done by Shashank (or with his go-ahead).

```
phone / laptop browser ──► WEB project (Next.js, https://<web>.vercel.app)
                              │  rewrites /api/* and /health (server side, same origin for the browser)
                              ▼
                           API project (FastAPI as one Python Vercel Function, https://<api>.vercel.app)
                              │  pooled connection (PgBouncer), sslmode=require
                              ▼
                           Neon Postgres + pgvector (Free plan)
cron-job.org ──every 5 min──► https://<api>.vercel.app/api/cron/tick   (Authorization: Bearer <CRON_SECRET>)
laptop helper (agent/) ─────► https://<web>.vercel.app/api/agent/* (device token)
```

Why an outside timer: Vercel Hobby cron jobs run at most once a day, with ±59 min precision, and a more
frequent expression fails the deployment. Reminders need a check every 5 minutes, so cron-job.org (free)
calls the tick endpoint instead, and the API runs with `SCHEDULER_ENABLED=false` (no APScheduler).

## Read this first: the free Neon plan cannot stay awake 24/7

- Neon Free gives **100 CU-hours per project per month**. Compute suspends after **5 minutes** idle
  (can't be turned off on Free). The smallest compute is **0.25 CU**. When the hours run out, compute is
  **suspended until the next billing period** (data is kept).
- A tick every 5 minutes touches the database every 5 minutes, so the database never gets 5 idle minutes and
  never suspends: 0.25 CU × ~744 h = **~186 CU-hours a month**. That is more than the 100 allowed, so the
  database would stop part-way through each month. This is our arithmetic from Neon's published numbers.
- Rough budget for other timer schedules (ticks only, before Shashank's own use; our estimate):

  | Timer | Database awake | CU-hours/month (0.25 CU) | Fits 100? | Reminder lateness |
  |---|---|---|---|---|
  | every 5 min, all day | ~100% | ~186 | No | ≤ 5 min |
  | every 10 min | ~50–55% | ~95–100 | Borderline, no room for use | ≤ 10 min |
  | every 15 min | ~35% | ~65 | Yes | ≤ 15 min |
  | every 15 min + `interval_jobs=false` job every 5 min, 07:00–23:00 IST only | ~70% | ~130 | No | ≤ 5 min daytime |

- **Decision needed from Shashank** before going live:
  1. Free and a 15-minute timer (a deadline reminder can arrive up to 15 minutes late: between 60 and 45
     minutes before the deadline), or
  2. Neon's paid plan (keeps the 5-minute timer), or
  3. A later code change in REMIND: send reminders whose fire time falls inside the next timer window, so a
     15-minute timer still sends them on time (never late, up to 15 minutes early). Not done here: it changes
     reminder behaviour outside this task's scope.
- The deploy steps below say "every 5 minutes" because that is the CLAUDE.md rule; change it in step 8 to
  match the decision.

## What was built for serverless

| File | What it does |
|---|---|
| `app.py` | Vercel entrypoint. Re-exports `app` from `api.main`. |
| `pyproject.toml` | `[project].dependencies` = exactly `api/requirements.txt` (a test enforces it; `pgserver`, pytest, ruff, mypy are not shipped). `[tool.vercel] entrypoint = "app:app"`. |
| `.python-version` | `3.12` (Vercel's default; same as the laptop venv). |
| `vercel.json` | `functions."app.py"`: `maxDuration: 300` (Hobby maximum) and `excludeFiles` for web/, agent/, api/tests/, docs/, scripts/, .pgdata, tools/, node_modules, .venv, `__pycache__`. |
| `.vercelignore` | Allowlist: only `app.py`, `api/` (minus `api/tests`, `requirements-dev.txt`), `pyproject.toml`, `vercel.json`, `.python-version` are uploaded. `.env`, `.pgdata/`, `web/`, `agent/` never leave the laptop. |
| `web/.vercelignore` | Keeps `node_modules`, `.next`, test output and `.env*` out of the web upload. |
| `api/cron.py`, `api/routes/cron.py` | `GET`/`POST /api/cron/tick` (see below). |
| `api/startup.py`, `api/main.py` | With `SCHEDULER_ENABLED=false`: APScheduler never starts; startup hooks (embedder and search-key checks, source rows; no index is built) run once per cold start on the first request, thread-safe, failures logged and never fatal. |
| `api/db.py`, `api/config.py` | `DB_POOL=auto` → SQLAlchemy `NullPool` when the scheduler is off (Neon's PgBouncer does the pooling). New settings `CRON_SECRET`, `CRON_TIME_BUDGET_S`, `DB_POOL`. |
| `web/next.config.ts` | Strips a trailing `/` from `API_ORIGIN`; on Vercel builds (`VERCEL=1`) the build fails unless `API_ORIGIN` starts with `https://`. |
| `scripts/deploy_check.py` | Lists missing or unsafe production variables for both projects, by NAME only. |
| `api/tests/test_deploy_serverless.py` | 23 tests (auth, gating, budget, lazy startup, no APScheduler, pool, config files, deploy_check). |

### The tick endpoint

- Auth: `Authorization: Bearer <CRON_SECRET>`, constant-time compare. Missing/wrong header, or an empty
  `CRON_SECRET`, → **401**. No session cookie involved.
- Every call: `reminders`.
- `daily_brief`: when IST time ≥ `BRIEF_HOUR_IST:BRIEF_MINUTE_IST` and today's (IST date) row in `briefs` has
  not been sent. A failed attempt is retried on the next tick; `send_daily_brief` is idempotent too.
- Every other job in `api.scheduler.REGISTRY` with `minutes=N` (`sync_drive`, `sync_gmail`, `sync_granola`,
  `sync_keep`, `sync_calendar`, `sync_nexus`, `embedding_backfill`, `revise_prebuild`): only when N minutes
  (minus 60 s jitter slack) have passed since that job's last heartbeat, most overdue first. Disabled sources
  return at once.
- Time box: no new interval job starts after `CRON_TIME_BUDGET_S` (default 20 s); the rest are reported as
  `deferred` and run on a later tick. A job already running is not interrupted (Vercel stops the function at
  300 s; the job's transaction then rolls back and is retried later).
- Every job goes through `scheduler.run_job` (own transaction + `pg_try_advisory_xact_lock`), so overlapping
  ticks never run the same job twice; a held lock is reported as `locked`.
- `?interval_jobs=false`: reminders + brief only (always quick).
- Response: `{"ran": [ids], "locked": [ids], "deferred": [ids], "counts": {...}, "ms": n}`. No content.

## Verified facts (official docs, read 25 Oct 2026)

| Fact | Source |
|---|---|
| FastAPI entrypoint: a top-level `app` in `app.py`, `index.py`, `server.py`, `main.py`, `wsgi.py` or `asgi.py` (root, `src/`, `app/`), or `tool.vercel.entrypoint = "module:app"` in `pyproject.toml`. | https://vercel.com/docs/frameworks/backend/fastapi , https://vercel.com/docs/functions/runtimes/python |
| When a Python framework preset is detected, files under `/api` do **not** become separate functions (our `api/` package is safe). | https://vercel.com/docs/functions/runtimes/python/api-directory |
| Python versions 3.12 (default), 3.13, 3.14; set via `pyproject.toml`, `.python-version` or `Pipfile.lock`. | https://vercel.com/docs/functions/runtimes/python/python-version |
| Dependencies from `pyproject.toml` (with/without `uv.lock`), `requirements.txt`, or Pipfile. | https://vercel.com/docs/functions/runtimes/python |
| Manifest discovery walks up from the entrypoint; in one directory `pyproject.toml` is chosen before Pipfile and `requirements.txt`, even with no dependencies listed. That is why the root `pyproject.toml` lists the runtime dependencies. | Vercel builder source: https://github.com/vercel/vercel/blob/main/packages/python-analysis/src/manifest/package.ts |
| Python bundle limit **500 MB** uncompressed (Large Functions beta up to 5 GB). No tree-shaking; use `excludeFiles` under `functions` in `vercel.json`. | https://vercel.com/docs/functions/limitations , https://vercel.com/docs/functions/runtimes/python |
| Hobby max duration **300 s** (default and maximum, Fluid compute). Memory 2 GB / 1 vCPU. Request/response body **4.5 MB**. | https://vercel.com/docs/functions/limitations |
| `functions` keys are globs of function paths; `maxDuration`, `includeFiles`, `excludeFiles`; memory can't be set in `vercel.json` with Fluid compute. | https://vercel.com/docs/project-configuration/vercel-json |
| FastAPI lifespan is supported; shutdown cleanup is limited to 500 ms. | https://vercel.com/docs/frameworks/backend/fastapi |
| Hobby cron: once per day, ±59 min precision; more frequent expressions fail the deployment. | https://vercel.com/docs/cron-jobs/usage-and-pricing |
| `.vercelignore` in the project root; `/*` + `!name` allowlist pattern. | https://vercel.com/docs/deployments/vercel-ignore |
| `VERCEL=1` is set at build and runtime when system env vars are exposed. | https://vercel.com/docs/environment-variables/system-environment-variables |
| Standard Protection (default) protects everything **except production domains**; generated deployment URLs are protected. So `API_ORIGIN` and the cron URL must use the API's **production domain**. | https://vercel.com/docs/deployment-protection |
| Secret env vars are write-only after saving (so `vercel env pull` can't show them; use `deploy_check.py --api-names`). | https://vercel.com/docs/environment-variables/sensitive-environment-variables |
| Neon via Vercel Marketplace injects `DATABASE_URL` (pooled, PgBouncer) and `DATABASE_URL_UNPOOLED` (direct), plus `PG*`/`POSTGRES_*`. | https://neon.com/docs/guides/vercel-managed-integration |
| Neon pooler = PgBouncer **transaction mode**: no session advisory locks, `SET`, `LISTEN`, SQL `PREPARE`; protocol-level prepared statements OK. Use **direct** for migrations. (We only use transaction-scoped advisory locks.) | https://neon.com/docs/connect/connection-pooling |
| `CREATE EXTENSION IF NOT EXISTS vector;` enables pgvector (migration 0001 runs exactly this). | https://neon.com/docs/extensions/pgvector |
| Neon Free: $0, 1 GB storage per project, 100 CU-hours per project per month, suspends after 5 min idle (can't disable), out of hours → compute suspended until next period. | https://neon.com/pricing , https://neon.com/docs/introduction/plans |
| cron-job.org: free, every minute at most, custom headers supported, **30 s request timeout**, GET/POST. | https://cron-job.org/en/faq/ |

## Bundle size estimate

Installed size of the full dependency closure of `api/requirements.txt` (88 distributions), measured in the
laptop venv (Windows wheels): **≈ 341 MB**, under the 500 MB Python limit with ~159 MB to spare. Biggest:
google-api-python-client 112 MB (109 MB of it is bundled discovery JSON for every Google API), numpy 54 MB
(+21 MB `numpy.libs`), SQLAlchemy 19 MB, Pillow 16 MB, psycopg-binary 15 MB. App code (`api/`) < 1 MB.
Linux wheels differ somewhat (UNVERIFIED exact Linux size). No trim is needed now. If a later build reports the
limit: drop the unused `googleapiclient/discovery_cache/documents/*.json` except `gmail.v1`, `drive.v3`,
`calendar.v3` (and `keep.v1`) with `excludeFiles`; UNVERIFIED whether `excludeFiles` reaches installed
site-packages, so test it before relying on it.

## Step by step

You need: a Vercel account on Hobby, Node.js (for `npx`), the laptop venv, a cron-job.org account, and your
Google OAuth client. Run commands in PowerShell from `C:\Users\Admin\Documents\chief-of-staff`.
`npx vercel ...` asks you to log in the first time (`npx vercel login`).

1. **Create both projects (no deploy yet).**
   - Repo root (API): `npx vercel link` → "Link to existing project?" No → name it e.g. `cos-api`.
     When asked about settings, keep detected defaults (framework FastAPI/Python, root directory `./`).
   - Web: `cd web; npx vercel link` → new project, e.g. `cos-web` (framework Next.js). `cd ..`
   - `vercel link` creates `.vercel/` folders; they are git-ignored.
   - In the dashboard, note each project's **production domain** (Settings → Domains), e.g.
     `cos-api.vercel.app` and `cos-web.vercel.app`. Below: `<api>` and `<web>`. (The exact domain depends on
     name availability: UNVERIFIED until you see it.)
   - Optional, lower latency: set the API project's function region (Settings → Functions) to the region
     you will pick for Neon (for example Singapore `sin1` with Neon AWS `ap-southeast-1`; UNVERIFIED that
     these are offered to your account). Hobby allows one region.

2. **Create the Neon database through the Vercel Marketplace.** Dashboard → `cos-api` → Storage → Create
   Database → Neon → **Free** plan → region (same as above) → connect it to `cos-api` for **Production**
   only. This adds `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct). Check in the Storage tab
   that the URL contains `sslmode=require` (UNVERIFIED that it always does; add `?sslmode=require` if not).
   Do not connect the database to `cos-web`.

3. **Create the tables from the laptop (direct connection, per Neon's advice for migrations).**
   ```powershell
   $env:DATABASE_URL = Read-Host "Paste the Neon DIRECT connection string (DATABASE_URL_UNPOOLED)"
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m alembic current      # expect 0005 (head)
   Remove-Item Env:DATABASE_URL
   ```
   Migration 0001 runs `CREATE EXTENSION IF NOT EXISTS vector`. If Neon refuses it, run that line once in
   Neon's SQL Editor and repeat `upgrade head`.

4. **Make the production secrets** (fresh ones; do not reuse the laptop's). Each command prints one value to
   your own terminal; paste it straight into step 5 and into your password manager. Never commit or share them.
   ```powershell
   .venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # DATA_ENCRYPTION_KEY
   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"                                # SESSION_SECRET
   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"                                # CRON_SECRET
   .venv\Scripts\python -c "import sys; sys.path.insert(0, 'scripts'); import gen_secrets as g; print(*g._vapid_pair(), sep='\n')"   # line 1 VAPID_PUBLIC_KEY, line 2 VAPID_PRIVATE_KEY
   ```
   Keep `DATA_ENCRYPTION_KEY` safe: without it the production data can't be read.

5. **Environment variables, API project (`cos-api`, Production).** In the repo root, for each NAME run
   `npx vercel env add NAME production` and paste the value when asked (choose type **Secret** for secrets),
   or use the dashboard (Settings → Environment Variables).

   | NAME | Value |
   |---|---|
   | `APP_ENV` | `production` |
   | `APP_BASE_URL` | `https://<web>` (the WEB domain: OAuth redirect and cookies live there) |
   | `ALLOWED_EMAIL` | your MESA Google address |
   | `SESSION_SECRET`, `DATA_ENCRYPTION_KEY`, `CRON_SECRET` | from step 4 (Secret) |
   | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | from step 4 (private = Secret) |
   | `VAPID_SUBJECT` | `mailto:<your email>` |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | from your OAuth client (secret = Secret) |
   | `SCHEDULER_ENABLED` | `false` |
   | `DATABASE_URL` | already added by Neon in step 2 (pooled) |

   Optional (defaults apply if absent): `LLM_PROVIDER`, `GEMINI_API_KEYS`, `GEMINI_DATA_POLICY`,
   `EMBEDDINGS_PROVIDER`, `SOURCE_*_ENABLED`, `GMAIL_SINCE`, `DRIVE_FOLDER_IDS`, `CRON_TIME_BUDGET_S`,
   `BRIEF_HOUR_IST`, `BRIEF_MINUTE_IST`. Never set `DEV_LOGIN` or `FIXTURES` in production.
   Start with sources off; turn them on one by one after the first sign-in.

6. **Environment variable, web project (`cos-web`, Production).** `cd web; npx vercel env add API_ORIGIN production`
   → `https://<api>` (production domain, no trailing `/`). `cd ..`
   `API_ORIGIN` is read when the web app is **built**, so redeploy the web project whenever it changes.

7. **Check, then deploy.**
   ```powershell
   npx vercel env ls production > $env:TEMP\api-names.txt
   cd web; npx vercel env ls production > $env:TEMP\web-names.txt; cd ..
   .venv\Scripts\python scripts\deploy_check.py --api-names $env:TEMP\api-names.txt --web-names $env:TEMP\web-names.txt
   npx vercel deploy --prod                 # API, from the repo root
   cd web; npx vercel deploy --prod; cd ..  # web
   ```
   Smoke test: `https://<api>/health` → `{"status":"ok"}`; `https://<web>/health` → same (through the
   rewrite); `curl.exe -i https://<api>/api/cron/tick` → `401`. The Vercel build log should show the
   dependencies from `pyproject.toml` and no `pgserver`.

8. **Timer on cron-job.org.** Create cronjob → URL `https://<api>/api/cron/tick` → schedule every 5 minutes
   (or as decided in "Read this first") → Advanced: method `POST`, header `Authorization` with value
   `Bearer <CRON_SECRET>` → save → "Test run": expect HTTP 200 and JSON with `"reminders"` in `ran`.
   Optional split: a 5-minute job on `.../api/cron/tick?interval_jobs=false` (reminders + brief, always fast)
   plus a 15-minute job on `.../api/cron/tick` (syncs). cron-job.org now holds `CRON_SECRET`: if you ever
   suspect a leak, change it in Vercel (`npx vercel env rm CRON_SECRET production`, add a new one, redeploy)
   and in the cron job.

9. **Google OAuth client** (Google Cloud console → APIs & Services → Credentials → your Web client):
   add Authorized redirect URI **`https://<web>/api/auth/callback`** and Authorized JavaScript origin
   `https://<web>`. Keep the localhost ones for development. Then open `https://<web>`, sign in, and grant
   the scopes on the one consent screen.

10. **Phone and laptop helper.** On the phone open `https://<web>` in Chrome → Install app → Settings →
    enable notifications → "Send test push". Laptop helper: set its `api_url` to `https://<web>` (or
    `https://<api>`), create a new device token in Settings, and re-run it.

11. **Afterwards.** Settings → scheduler shows a heartbeat per job within ~5 minutes. Update
    `docs/PROGRESS.md`.

### Later updates

Schema change: run step 3 again **before** deploying the API. Code change: `npx vercel deploy --prod` in the
repo root (API) and/or in `web/`. Changing `API_ORIGIN` needs a web redeploy.

## Known limits and risks

- **Neon compute hours** (see top). Also: the first request after the database has suspended waits for it to
  wake (cold start; UNVERIFIED duration, typically a few hundred ms per Neon).
- **Big first syncs.** One sync job is one transaction. If a first Drive/Gmail sync takes longer than 300 s,
  Vercel stops it, it rolls back, and it never gets further. Keep `GMAIL_SINCE` recent and
  `DRIVE_FOLDER_IDS` small at first, then widen step by step.
- **cron-job.org 30 s timeout.** A sync that runs longer is marked failed there, while Vercel keeps running it
  up to 300 s (UNVERIFIED: that a Python function keeps running after the caller disconnects). cron-job.org
  may disable a job after many failures in a row (UNVERIFIED). The split in step 8 keeps reminders separate.
- **Keyword search is in the database (blind index), not per function instance.** Nothing is built at cold start.
  After deploying migration 0008 the `reindex_search` job backfills the old passages (a few minutes of timer
  ticks; Settings shows nothing special, searches simply include more passages as they are indexed). It needs the
  production `DATA_ENCRYPTION_KEY`, so it runs on the server, not on a laptop.
- **4.5 MB request limit**: laptop helper uploads (`AGENT_MAX_PASSAGES_PER_REQUEST=500`) must stay under it;
  lower the setting if an upload gets HTTP 413.
- **Web → API proxy timeout**: long requests go through the Next.js rewrite; UNVERIFIED what timeout Vercel
  applies to external rewrites.
- Logs: unchanged rules; the tick logs job ids, counts and duration only.

## UNVERIFIED

- Exact production domains of the two projects (name availability).
- Linux installed size of the dependencies (estimate is from Windows wheels).
- Whether Vercel's `uv` install honours `requires-python = ">=3.11"` together with `.python-version` 3.12 (both
  allow 3.12, the default).
- Whether `excludeFiles` can trim installed site-packages (only needed if the bundle grows).
- That Neon's Marketplace connection string includes `sslmode=require`, and pgvector permission for the default
  role on Free (Neon's page says to run the statement; it does not name the role).
- Region names offered to this account (Vercel `sin1`, Neon `ap-southeast-1`).
- Python function behaviour after the cron caller disconnects; cron-job.org auto-disable rule.
- Vercel timeout for external rewrites; Neon wake-up time.
