# CLAUDE.md: Chief of Staff (personal, single user)

## What this is
A private, single-user "Chief of Staff" app for Shashank Jani, an MBA student at MESA School of Business in a 12-month programme with many courses, projects and deadlines.
It brings his information from Nexus (MESA's course portal), Gmail, Google Drive, Google Calendar, chosen laptop folders, Granola meeting notes and (if allowed) Google Keep into one place.
It solves three problems:
1. FIND: any file, note or answer in under 1 minute, with its source.
2. REMIND: every Nexus deadline, an 8:00 AM IST daily brief, and a push notification 60 minutes before each deadline.
3. REVISE & PREP: all material for a subject, a term or an interview gathered in under 1 minute.

## Who uses it
Only Shashank, on his laptop (browser) and his phone (installed web app / PWA).
Timezone: Asia/Kolkata (IST, UTC+05:30, no daylight saving) for every displayed date, time and schedule. Store all timestamps in UTC; display in IST.

## Product principles
- Minimal on the surface, powerful underneath. The screen never looks cluttered.
- Show everything; Shashank decides. Every reminder and item is shown. He can delete any item. Anything not deleted stays. There is no "keep" button.
- Delete means hide inside this app only. Never delete, edit, archive or mark-as-read anything in Nexus, Gmail, Drive, Calendar, Granola or Keep. Deleted items never come back on the next sync. After a delete, an Undo toast shows for 5 seconds. Settings → Deleted items lets him restore anything.
- Never make things up. Every answer carries its source. If the retrieved documents do not directly and specifically contain the answer, the reply is exactly this one line and nothing else:
  Not found in the documents provided.
- Never act outside the app without a tap. Email: draft only, never send. Calendar: create an event only after he taps Confirm.

## UI rules (apply to every screen)
- One line per item on the surface: a type icon, a short title, and at most one small meta (a time or a due date). Nothing else on the surface.
- Everything else lives in the item's description, which is closed by default and opens when he taps or clicks the item: source, folder path, location inside the file, quote, links, AI description, tags, change history, sync time.
- For answers: the answer sentence is on the surface; its sources are inside the description.
- Tabs: Today · Find · Revise · Tools. Settings opens from an icon, not a tab.
- Phone: bottom tab bar. Laptop: left sidebar.
- One command box at the top of every tab. The router decides what he means.
- Mobile first, then laptop. Light and dark mode follow the system setting.
- Fast: show skeletons instantly, stream results as they arrive, never show a blank screen.
- Accessible: tap targets at least 44 px, readable contrast, full keyboard navigation on laptop.
- Delete on phone: swipe left. Delete on laptop: trash icon on hover. Both show Undo.
- No pop-ups, banners or badges unless something is broken or due. Status details belong in Settings.

## Architecture (decided)
- web/: Next.js (App Router, TypeScript), Tailwind CSS, shadcn/ui. Installable PWA with Web Push.
- api/: Python 3.11+ with FastAPI. Owns integrations, indexing, search, the router, LLM calls and the scheduler.
- agent/: a small Python "laptop helper" that indexes chosen laptop folders and sends extracted text to api/ over HTTPS. It runs only while the laptop is on, which is fine because laptop files only change then.
- Database: PostgreSQL with the pgvector extension. Neon is the default choice; confirm with Shashank before creating anything.
- Search: hybrid. BM25 via the rank_bm25 library (BM25Okapi) plus vector similarity, merged with Reciprocal Rank Fusion.
- Scheduler: runs inside the always-on backend. Reminder check every 5 minutes. Daily brief at 08:00 IST.
- LLM layer: one module (api/llm.py) behind a single interface so models and providers can be swapped. Ask Shashank which provider and model to use; do not assume.
- Build and test on localhost first. Deploy to an always-on host only in PROMPT 6.

## Data sources and access (narrowest scope that does the job)
| Source | Access | OAuth scope / method |
|---|---|---|
| Login | identity only | openid, email, profile |
| Gmail | read-only | https://www.googleapis.com/auth/gmail.readonly |
| Google Drive | read-only | https://www.googleapis.com/auth/drive.readonly |
| Google Calendar | read and write events | https://www.googleapis.com/auth/calendar.events |
| Google Keep | read-only, only if MESA's admin allows it | https://www.googleapis.com/auth/keep.readonly |
| Nexus | read-only | Method decided in PROMPT 3 after inspecting Nexus |
| Granola | read-only | Method decided in PROMPT 2 based on his plan |
| Laptop folders | read-only | agent/ |

Why these scopes: the app never needs to change his email or files, so Gmail and Drive stay read-only. It must create calendar blocks, so Calendar gets events read-write (not full calendar settings).
Never request gmail.compose, gmail.send, gmail.modify or full drive. gmail.compose allows sending, so it is not allowed.
All Google scopes are requested on ONE consent screen (Case 4 requirement).

## Engineering rules: do not break the code
1. Read CLAUDE.md and docs/PROGRESS.md before starting any prompt.
2. Work in small steps. After each step run lint, type-check and tests. Fix every failure before moving on.
3. Commit to git after every passing step with a clear message. Never commit secrets.
4. Never rewrite or refactor working code outside the current prompt's scope. If you think something outside scope should change, ask first.
5. Never delete files, tables or data without asking.
6. Every integration sits behind its own feature flag and error boundary. If one source fails, the rest of the app keeps working and Settings shows the error with its time (for example "Nexus sync failed at 07:55, retrying").
7. Database changes go only through Alembic migrations. Never edit the database by hand.
8. Pin dependency versions. Prefer official SDKs and well-maintained libraries.
9. When unsure about any fact (an API, a limit, a price, a field name, a URL format), check the official documentation or ask Shashank. Never guess. Write UNVERIFIED next to anything you could not confirm, and list it in your report.
10. Tests never call live services. Use recorded fixtures.
11. At the end of every prompt, update docs/PROGRESS.md: what was built, how to run it, test results, UNVERIFIED items, known issues, and which prompt is next.
12. Explain each step to Shashank in one short plain-English line. He is an MBA student, not a full-time developer.
13. Do not ask a question that has already been answered in this file, `CLAUDE.md`, `docs/PROGRESS.md`, prior user answers or the existing codebase. Reuse the recorded answer and only ask for genuinely missing or changed information.

## Data safety model (decided: "cloud, locked down")
The backend and database run in the cloud so reminders fire with the laptop shut and search works from the phone anytime. To keep that cloud copy safe:
- App-level encryption: the app encrypts sensitive text BEFORE it reaches the database, using a key that lives only in the server's environment variables, never in the database. A database leak on its own exposes no readable text. Encrypted fields: document chunk text, AI descriptions, email subjects and bodies, item payloads (descriptions), drafts, OAuth tokens and any Nexus/Granola credentials.
- Not encrypted (needed for search and sorting): embedding vectors, timestamps, IDs, source types. Note in docs/SECURITY.md that embeddings are numbers, not readable text, but are not zero-information.
- BM25 runs in memory on decrypted text inside the API process; decrypted text is never written to disk or logs.
- Store only what the features need. Do not store attachments' raw files; store extracted text only.
- One-click "Delete all my data" in Settings: wipes every table except the login allowlist, revokes Google tokens, and logs Shashank out. It asks for confirmation by typing DELETE.
- Before choosing the database host and LLM provider, check and record in docs/SECURITY.md (with links): whether they encrypt data at rest, and whether the LLM provider trains on API data. Mark anything you cannot confirm as UNVERIFIED.

## Security rules
- Single user. Login with Google; allow only the email in .env ALLOWED_EMAIL. Everyone else gets 403.
- Secrets live in .env, which is never committed. .env.example lists variable names only.
- OAuth refresh tokens and any Nexus/Granola credentials are encrypted at rest with a key from .env (same app-level encryption as above).
- HTTPS only once deployed. Session cookies are Secure, HttpOnly and SameSite.
- The laptop helper authenticates with its own revocable device token.
- Send the LLM only what it needs: the request plus the retrieved passages (max 8). Never send the whole corpus.
- Logs never contain email bodies, document text, passwords or tokens.

## Component-map contract and product-quality gate
- The supplied Chief of Staff Components Map is the architecture source of truth. Preserve the separation between source connectors, sync scheduler, laptop helper, indexer, router, FIND, REMIND, REVISE & PREP, ACTIONS, encrypted storage and human-confirmation steps. Do not collapse these into a generic chatbot or one large function.
- The primary interface is the installable PWA with Today, Find, Revise and Tools tabs. Telegram is not in v1. The Case 4 screenshot's Telegram wording conflicts with this decision; record the discrepancy in `docs/REQUIREMENTS.md` rather than silently changing scope.
- Every external source is an isolated adapter with a feature flag, sync cursor, health status, bounded retries and independent error handling. A source failure must not stop unrelated sources.
- Scheduled operations must be idempotent and safe if workers overlap or restart. Use database constraints/transactions and a distributed lock or PostgreSQL advisory lock for singleton jobs. Never assume only one process exists in production.
- All answers and AI-generated key points are evidence-gated by code, not trust in the prompt alone. Validate citation IDs and exact quotes before displaying output.
- Do not cache decrypted personal content in browser storage, service-worker caches, analytics, telemetry or logs. Cache only the minimum app-shell assets needed for PWA startup unless a separately reviewed security design approves more.
- Keep data contracts typed and validated at boundaries. Prefer additive schema migrations and explicit backfills; never manually edit a live database.
- For each integration, record the official documentation URL, confirmed scopes, access method, limits, test fixture and known failure mode. If unverified, mark `UNVERIFIED` and disable it rather than fabricating a working path.
- UI quality gate: responsive layout, system light/dark mode, accessible focus/keyboard interactions, at least 44px touch targets, no horizontal overflow, clear loading/empty/error/offline states and one-line rows with details closed by default.
- Security gate: do not deploy with failing tests, hard-coded secrets, broad OAuth scopes, public access to personal data, unverified write operations, missing migration/back-up procedures or unreviewed destructive commands.

## Glossary
- Item: anything shown on the surface (deadline, event, file, answer, task, note, draft).
- Description: the hidden detail panel of an item, opened on tap or click.
- Source: where an answer came from: document name + exact location (page, slide, sheet + rows, heading, email subject + date, meeting title + date) + a verbatim quote + an open link.
- Brief: the 8:00 AM IST daily summary.
- Pack: a grouped list of every document for one subject, term or interview.
