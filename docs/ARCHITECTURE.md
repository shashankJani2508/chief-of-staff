# Architecture and build contract

The Components Map (`docs/components-map.webp`) is the source of truth for responsibilities and data
flow. This file pins down how that map becomes code: module ownership, the shared contracts every
module uses, and the HTTP API the web app calls. `CLAUDE.md` rules apply everywhere.

## Decisions recorded (from Shashank, 24 Oct 2026)

| Question | Answer | Consequence |
|---|---|---|
| Project folder | Claude chooses | `C:\Users\Admin\Documents\chief-of-staff` |
| Q2 Phone | OPPO Reno 12 5G (Android) | Install via Chrome; Web Share Target enabled |
| Q3 AI provider | Google Gemini API (event keys given in chat; stored only in `.env`) | `LLM_PROVIDER=gemini`, models `gemini-3.5-flash-lite` (fast) / `gemini-3.5-flash` (smart), embeddings `gemini-embedding-2` @ 768 dims |
| Gemini tier | Event keys are free tier | Google may use free-tier data, so `GEMINI_DATA_POLICY=fixtures_only`: real personal text is never sent; needs a paid key + `GEMINI_DATA_POLICY=all` |
| Q4 Internal OAuth app | Unknown | `docs/GOOGLE_SETUP.md` covers Internal and External (7-day token expiry in Testing) |
| Docker | Not installed | Local DB = embedded Postgres 16 + pgvector 0.6.2 via `pgserver` (`DATABASE_URL=embedded`) |
| Telegram | Not in v1 | PWA only; mismatch with Case 4 screenshot recorded in `docs/REQUIREMENTS.md` |
| Still open | Q1 Nexus, Q5–Q11, Q12 (Case 4 Task 3), Q13, Q14 | Features stay behind flags; nothing is invented |

## Runtime layout

```
browser / installed PWA ──► web/ (Next.js, localhost:3000) ──/api/*, /health proxy──► api/ (FastAPI, :8000)
laptop helper (agent/) ──HTTPS + device token──► api/ /api/agent/*
api/ ──► PostgreSQL + pgvector (embedded locally, Neon in production)
api/ ──► Google APIs (Gmail RO, Drive RO, Calendar events), Gemini (LLM + embeddings)
api/ in-process scheduler (APScheduler + advisory locks): syncs, reminders (5 min), brief (08:00 IST)
   (serverless/Vercel: SCHEDULER_ENABLED=false, an external timer calls /api/cron/tick instead; docs/DEPLOY.md)
```

The web app proxies `/api/*` and `/health` to the API (Next.js rewrites), so the session cookie is
same-origin. The OAuth redirect URI is `http://localhost:3000/api/auth/callback`.

## Shared core (already written and tested; do not edit; if you need a change, say so in your report)

| Module | Provides |
|---|---|
| `api/config.py` | `get_settings()`, `REFUSAL`, `GOOGLE_SCOPES`, `TIMEZONE`, tunables (passage sizes, RRF_K=60, MAX_ANSWER_PASSAGES=8, UNDO_SECONDS=5) |
| `api/crypto.py` | `encrypt/decrypt/encrypt_json/decrypt_json` (Fernet, MultiFernet rotation) |
| `api/db.py` | `get_db` (FastAPI dep), `session_scope()`, `try_advisory_xact_lock`, embedded Postgres |
| `api/models/*` | Every table (migrations 0001–0005). `EncryptedText`/`EncryptedJSON` columns encrypt automatically |
| `api/schemas.py` | `ItemOut`, `Description`, `Section`, `Chip`, all `*Result` types, `CommandIn/CommandOut` |
| `api/handlers.py` | `@handler(intent)`, `HandlerRequest`, `dispatch()` (stub line until a feature registers) |
| `api/llm.py` | `get_llm().generate_json(purpose, system, prompt, schema, personal, tier)`, `generate_text`, `FakeLLM`, `set_llm`, `PersonalDataBlocked`, `LLMError` |
| `api/embeddings.py` | `get_embedder().embed_documents([(title, text)], personal=)`, `.embed_query(text)`, `.name`, `.dim` |
| `api/scheduler.py` | `@job("id", minutes=N)` / `@job("id", cron={"hour": 8, "minute": 0})` (IST), advisory lock per run, heartbeat |
| `api/startup.py` | `@startup_hook("name")` (run on API start, each in its own transaction) |
| `api/push.py` | `send_push(db, dedupe_key=, title=, body=, url=)` (unique dedupe key = never twice), `send_test_push` |
| `api/deps.py` | `DB`, `User` (401 unless signed in as ALLOWED_EMAIL), `Device` (laptop token), `set_session_cookie`, `bump_session_epoch`, `hash_token` |
| `api/google_client.py` | `google_service(db, "gmail"/"drive"/"calendar", version)`, `GoogleNotConnected` |
| `api/sources/base.py` | `DocumentRef`, `SourceAdapter`, `run_source_sync`, `record_success/failure`, `add_unreadable`, `ensure_source_rows`, `flag_enabled` |
| `api/parsing/__init__.py` | `ParsedPassage`, `extract_passages(data, filename, mime)` contract, `UnsupportedFile`, `ParseError` |
| `api/find/types.py` | `ScoredPassage`, `ScoredDocument` + signatures of `search_passages` / `search_documents` |
| `api/find/blind.py`, `api/find/fts.py` | Keyword search (no in-memory index): `passages.tsv` holds keyed-hash lexemes (HMAC of each token, key derived from the first `DATA_ENCRYPTION_KEY`); `fts.top` finds candidates with the GIN index, scores BM25 in Python with real corpus statistics (N, df, avg length from the table), then decrypts only the top results. Written by `index.upsert_document`; the resumable `reindex_search` job fills old rows (flag `search_index_partial`). `bm25.invalidate/rebuild` are no-op shims. |
| `api/find/verify.py` | `verify_quote(quote, passage_text)` (exact substring after whitespace + quote normalisation only) |
| `api/tests/conftest.py` | fixtures `db`, `client`, `auth_client`, `fake_llm`; per-process test DB; local embedder |

### Rules for every module
- **Privacy gate.** Pass `personal=True` to the LLM/embedder for any text from a real source (Gmail, Drive,
  laptop, Granola, Keep, Nexus, Calendar). Under `fixtures_only` this raises `PersonalDataBlocked`:
  catch it and degrade cleanly (store the passage with `embedding=NULL`, skip the AI description, and
  for ask_docs over real passages show `MessageResult("AI answers need a paid-tier Gemini key. Settings → AI.")`).
  Fixture documents (`source_type="fixture"`) and command-box text use `personal=False`.
- **Times.** Store UTC (`datetime` with tzinfo). Display IST. Parse user dates in code with
  `api/dates.py` (router feature), never in the LLM.
- **Items surface.** Build `ItemOut` with `title` (short, single line) + at most one `meta` string.
  Everything else goes in `description`. Set `dismiss_url`/`restore_url` for anything deletable.
- **Delete = hide in app only.** Never call any write/delete endpoint on Gmail/Drive/Nexus/Keep/Granola.
  The only external write in the codebase is Calendar `events.insert` after Confirm (and `events.delete`
  of that same stored event id on Undo).
- **Logs.** Ids, counts, durations, status codes and exception TYPES only. Never titles, text, queries, tokens.
- **Errors.** Every source and job is isolated; failures are recorded on `sources`/heartbeat, never raised
  past the feature boundary.
- **Fixtures.** Only when `settings.fixtures and settings.is_dev`; rows use `source_type="fixture"` and
  `ItemOut.fixture=True` (UI labels them). Never in production.
- **Tests.** pytest under `api/tests/test_<feature>_*.py`. No network: monkeypatch `google_service`,
  use `fake_llm`. Run your own tests with `.venv\Scripts\python -m pytest api/tests/test_<feature>_*.py`.
- **Style.** `ruff check api agent scripts` and `mypy api` must pass. Match the existing code's style:
  module docstring, typed functions, short comments only where the why isn't obvious.

## Module ownership (one owner per file; never edit another owner's files)

| Owner | Files |
|---|---|
| **core-api** | `api/routes/{auth,items,settings,push}.py`, `api/auth_google.py`, `api/items_service.py`, `api/dev/fixtures_core.py`, `api/delete_all.py`, `scripts/dev.ps1`, `scripts/dev.cmd`, `.env.example`, `README.md`, `api/tests/test_core_*.py` |
| **router** | `api/router.py`, `api/dates.py`, `api/routes/command.py`, `api/eval/router.py`, `api/eval/router_cases.yaml`, `api/tests/test_router_*.py` |
| **find** | `api/parsing/extract.py` (+ helpers in `api/parsing/`), `api/sources/{drive,gmail,granola,keep}.py`, `api/find/*` (except `types.py`, `verify.py`), `api/routes/{find,agent}.py`, `api/dev/fixtures_find.py`, `api/eval/find.py`, `api/eval/find_cases.yaml`, `api/tests/test_find_*.py` |
| **remind** | `api/remind/*`, `api/sources/{nexus,calendar}.py`, `api/routes/today.py`, `api/dev/fixtures_remind.py`, `docs/NEXUS.md`, `api/tests/test_remind_*.py` |
| **revise** | `api/revise/*`, `api/routes/revise.py`, `api/dev/fixtures_revise.py`, `api/tests/test_revise_*.py` |
| **actions** | `api/actions/*`, `api/routes/actions.py`, `api/dev/fixtures_actions.py`, `api/tests/test_actions_*.py` |
| **helper** | `agent/**` |
| **web** | `web/**` |
| **docs** | `docs/{REQUIREMENTS,GOOGLE_SETUP,SECURITY,PROGRESS}.md` |

Each feature's `handlers.py` registers its intents with `@handler`, its jobs with `@job`, and its startup
work with `@startup_hook`; `api/features/__init__.py` imports them all.

## HTTP API (all under `/api`, all require `User` unless noted)

Responses use the types in `api/schemas.py` (mirrored in `web/src/lib/types.ts`).

**core-api**
- `GET /api/auth/login` (public): redirect to Google consent (all scopes on one screen, `access_type=offline`, `prompt=consent`, `include_granted_scopes=true`, state + PKCE)
- `GET /api/auth/callback` (public): exchange code, verify the ID token email == ALLOWED_EMAIL (else **403, nothing stored**), store the encrypted refresh token, set the cookie, redirect to `/today`
- `POST /api/auth/dev-login` (public, **development only** and `DEV_LOGIN=true`, else 404): sign in as ALLOWED_EMAIL
- `GET /api/auth/me` (public): `{signed_in, email|null, google_connected, scopes, dev_login_available}`
- `POST /api/auth/logout`, `POST /api/auth/disconnect-google` (revokes the token at Google, deletes the row)
- `GET /api/items?kind=&include_dismissed=false` → `ItemOut[]`; `POST /api/items/{id}/dismiss|restore`; `GET /api/items/dismissed` → `ItemOut[]` (items + documents + drafts that are hidden, newest first)
- `GET /api/settings/status` → `{sources: ItemOut[] (kind "source", one line each, details in description), scheduler: {...}, ai: {provider, policy, models}, push: {vapid_public_key, devices}}`
- `POST /api/settings/delete-all` body `{"confirm": "DELETE"}` → wipes every table, revokes Google, bumps session epoch, clears cookie
- `GET /api/push/vapid-public-key` (public), `POST /api/push/subscribe` `{endpoint, keys:{p256dh,auth}, device_label}`, `POST /api/push/unsubscribe`, `POST /api/push/test` → `{devices, error}`

**router**: `POST /api/command` `CommandIn` → `CommandOut`

**find**
- `GET /api/find?q=&source=&doc_type=&course=&term=` → `ItemsResult` (find_file style, no LLM)
- `GET /api/find/recent` → `string[]` (last 5); `DELETE /api/find/recent`
- `POST /api/documents/{id}/dismiss|restore`; `PATCH /api/documents/{id}/tags` `{course, term, project, doc_type}` (sets `tags_locked`)
- `POST /api/sources/{type}/sync` (manual sync now)
- `POST /api/agent/ingest` (Device auth): `{documents:[{source_id, title, path, mime, modified_at, content_hash, passages:[{location,text,position}]}], deleted:[source_id]}`
- `GET /api/agent/ping` (Device auth); `POST /api/devices` `{label}` → `{token}` (shown once); `GET /api/devices`; `POST /api/devices/{id}/revoke`

**remind**
- `GET /api/today` → `{sections: Section[] (overdue[warning], today, coming_up, week_ahead on Mondays), synced_at, nexus: {enabled, status}}`
- `POST /api/today/refresh` (sync Nexus + Calendar now, then return `/api/today`)
- `POST /api/tasks` `{title, due_text?}` → `AddedResult`; `POST /api/tasks/{id}/complete`
- `GET /api/briefs` → `ItemOut[]`; `GET /api/briefs/{date}`; `POST /api/briefs/send-now`
- `GET /api/reminders/upcoming` → next 5 pending (IST)

**revise**
- `GET /api/revise/catalogue` → `{terms: [{term, courses:[{id, name, aliases, count}]}]}`
- `GET /api/revise/packs/course/{id}` → `PackResult`; `POST /api/revise/packs/interview` `{company, role}` → `PackResult`
- `POST /api/revise/packs/{pack_key}/hide/{document_id}` and `/unhide/{document_id}`
- `GET/POST/PATCH /api/revise/courses` (rename, merge, alias)

**actions**
- `GET /api/drafts` → `ItemOut[]`; `GET /api/drafts/{id}` → `DraftResult`; `PATCH /api/drafts/{id}`; `POST /api/drafts/{id}/dismiss|restore`
- `POST /api/actions/proposals/{id}/confirm` `{token}` → `AddedResult` (with `undo_url`, 30 s); `POST .../cancel`; `POST .../undo`
- `GET /api/tools` → `ItemOut[]`; `POST /api/tools`; `PATCH /api/tools/{id}`; `DELETE /api/tools/{id}`; `POST /api/tools/reorder`

## Web app (owner: web)

- Next.js (App Router, TypeScript, `src/`), Tailwind CSS, shadcn/ui primitives where useful, lucide-react icons.
- Routes: `/today`, `/find`, `/revise`, `/tools`, `/settings`, `/login`; `/` redirects to `/today`.
- Shell: bottom tab bar under 768px, left sidebar at ≥768px; Settings is an icon (top-right on phone, sidebar foot on desktop).
- The same `CommandBox` sits at the top of every tab: `POST /api/command` with `{text, context:{tab, pack_key?}}`
  and renders `CommandOut.result` by `type` (message, chips, items, answer, refusal, navigate, pack, draft, proposal, added).
- `ItemRow` = type icon + title + one meta; click/Enter/Space toggles `ItemDescription` (closed by default,
  `aria-expanded`, `aria-controls`). Description renders `fields`, `quotes`, `links` (laptop-only → "On your laptop"),
  `tags`, `history`, `note`, `actions`. Swipe-left (touch) or trash-on-hover/focus (mouse/keyboard) calls `dismiss_url`
  and shows an Undo toast for 5 s that calls `restore_url` (`role="status"`, `aria-live="polite"`).
- PWA: `manifest.webmanifest` (name "Chief of Staff", short_name "CoS", icons, theme colour, `share_target`
  → `/share?text=`), service worker caching only the app shell and static assets (never `/api/*`), push + `notificationclick` → open `url`.
- No personal content in localStorage/IndexedDB/service-worker caches.

## Wiring notes
- `api/features/__init__.py` imports each feature's `handlers.py`. Import your own jobs, startup hooks and
  `api/dev/fixtures_<feature>.py` from your `handlers.py` (core-api: from one of its route modules).
- Development fixtures (labelled, `source_type="fixture"`, seeded by startup hooks only when
  `settings.is_dev and settings.fixtures`): remind → 3 deadlines, 2 events, 1 task; find → a few
  fictional documents with passages (CV, case brief, ratios sheet, session notes, an email, a meeting note)
  that make the FIND eval runnable; revise → course catalogue entries for those documents;
  actions → 2 fixture tools. Seeding is idempotent (upsert by `source_id`).
- Startup hooks run in import order; core-api registers `ensure_source_rows`.
- New Python packages: don't install any. All needed packages are pinned in `api/requirements*.txt`
  and installed in `.venv`. If one is truly missing, say so in your report.
