# Chief of Staff

A private, single-user app for Shashank Jani (MBA, MESA School of Business) that brings Nexus deadlines,
Gmail, Google Drive, Google Calendar, chosen laptop folders, Granola meeting notes and (if allowed) Google
Keep into one calm place with four tabs (Today, Find, Revise, Tools). It finds any file or answer with its
source, reminds him of every deadline (8:00 AM IST daily brief plus a push 60 minutes before each one), and
gathers revision and interview packs in under a minute. It only reads his data: it never sends email or
changes anything at the source, and anything he deletes is only hidden inside the app.

## Status

Prototype, running on localhost. Each data source sits behind its own feature flag and is off until it is
set up and verified. In development you can sign in without Google (`DEV_LOGIN=true`) and see clearly
labelled fixture data (`FIXTURES=true`). Progress, test results and open items: `docs/PROGRESS.md`.

## First-time setup (Windows)

Needs Python 3.12 and Node.js 24. From the project folder, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This creates `.venv`, installs the pinned packages, writes the generated secrets into `.env`
(keep a copy of `DATA_ENCRYPTION_KEY` in your password manager), sets up the local database and installs
the web app. Then open `.env` and add `ALLOWED_EMAIL`, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`
(see `docs/GOOGLE_SETUP.md`). Every setting is explained in `.env.example`.

## Daily run

Double-click `scripts\dev.cmd`, or in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

It opens two windows (API on http://localhost:8000, web app on http://localhost:3000). Open
http://localhost:3000 in the browser.

## Tests and checks

```powershell
.venv\Scripts\python -m pytest api\tests          # backend tests (no live services)
.venv\Scripts\python -m ruff check api agent scripts
.venv\Scripts\python -m mypy api
cd web; npx playwright test                       # web tests
```

## Where things live

- `api/`: FastAPI backend (integrations, search, router, reminders, scheduler). `api/main.py` is the app.
- `web/`: Next.js installable web app (PWA).
- `agent/`: the laptop helper that indexes chosen folders.
- `docs/`: `ARCHITECTURE.md` (modules and HTTP API), `PROGRESS.md`, `REQUIREMENTS.md`,
  `GOOGLE_SETUP.md`, `SECURITY.md`, `BUILD_PROMPTS.md`.
- `CLAUDE.md`: the product brief and rules every change follows.
