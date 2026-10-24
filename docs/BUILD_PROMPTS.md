# Chief of Staff: Build Prompts for Claude Code (v2 — component-map aligned)

**Owner:** Shashank Jani · **Version:** 2 · **Date:** 24 Oct 2026
**Used for:** MESA AI and its Applications, Case 4 ("Your Own Chief of Staff"), and the Entrepreneurship 101 end-term (Chief Ops tab)

---

## Part A: Read this first (for Shashank, not for Claude Code)

### How to run this file

1. Make an empty folder called `chief-of-staff`. Put this file inside it at `docs/BUILD_PROMPTS.md`.
2. Open Claude Code in that folder.
3. Type exactly:
   `Read docs/BUILD_PROMPTS.md. Execute PROMPT 0 only. Before writing any code, ask me every question in its "Ask me first" list. Stop when every PROMPT 0 "Done when" check passes.`
4. When it finishes, check the result yourself. Then repeat the same line with PROMPT 1, then PROMPT 2, and so on.
5. **Run one prompt at a time, never two.** Each prompt depends on the previous one passing. Within each prompt, implement one small vertical slice at a time and test it before moving to the next slice.
6. Before editing, inspect `git status`, the current branch, the repository structure and existing test commands. Preserve uncommitted work. Never reset the repository, overwrite user changes, delete files, or run destructive commands. If existing changes conflict with the task, stop and ask.
7. If something breaks, type:
   `Stop. Do not reset or discard work. Explain what failed, identify the last known-good commit, and propose the smallest safe rollback. Ask before running any destructive Git command.`

### The six-block formula

Every prompt below has the same six blocks:

| Block | What it tells Claude Code |
|---|---|
| **ROLE** | Who it is while doing this job |
| **CONTEXT** | Everything it must know before starting |
| **TASK** | The exact steps, in order, starting with the "Ask me first" questions |
| **RULES** | What it must always do and must never do |
| **OUTPUT** | What it must hand back, and the "Done when" checklist |
| **EXAMPLES** | Concrete cases, expected results and test cases |

### V2: implementation contract from the component map

Treat the supplied **Chief of Staff · Components Map** as the system-design source of truth. It is an architecture and workflow map, not a visual UI mock-up. Build the screens as a polished product while preserving the responsibilities, data flow, trust boundaries, and human-confirmation steps below. Do not replace the architecture with a generic chatbot or a single giant LLM call.

#### Required end-to-end flow

1. **One-time setup and access.** Shashank signs in with the allowlisted Google account. One Google consent screen requests only the approved scopes in `CLAUDE.md`. Connect Gmail, Drive and Calendar through official Google APIs. Nexus, Granola, Keep and the laptop helper are independent, feature-flagged sources whose access method and availability must be verified. Encrypt tokens and credentials before database storage. Never ask Shashank to paste secret values into chat.
2. **Source connectors.** Each source has its own adapter, sync cursor, health, last-success timestamp, error state and feature flag. A failing source must not block the others. Default cadence: Gmail/Drive/Nexus every 15 minutes; Granola/Keep every 60 minutes only where the approved integration supports unattended sync; laptop files on change plus a 30-minute safety rescan; reminder check every 5 minutes; daily brief at 08:00 Asia/Kolkata. Verify cadence against documented limits before production.
3. **Laptop helper.** The helper reads only explicitly selected folders, extracts text and exact locations, never uploads raw files, authenticates with a revocable device token, uses HTTPS, maintains a bounded retryable offline queue, and reports a file name—not content—when parsing fails. A laptop-only file opened from the phone must say “On your laptop”.
4. **Passages and index.** Use 300–500-token passages with about 50-token overlap. Do not cross PDF pages, slides, spreadsheet sheets, email messages, meeting sections or other source boundaries. Preserve exact source locations. Use `rank_bm25.BM25Okapi` for keyword relevance and pgvector for semantic relevance, then merge with Reciprocal Rank Fusion. Rebuild the in-memory BM25 index after sync and on startup. Report corpus size and rebuild time.
5. **Per-file description.** Make one structured LLM call per changed document, using the title plus a limited excerpt (default about 2,000 characters). Return a grounded 1–2 line description and nullable tags. Never infer an unknown course, term or project. Shashank's corrections are app-local locked overrides and must not be silently overwritten by sync.
6. **Encrypted storage.** Encrypt document text, item descriptions/payloads, titles/paths where specified, drafts and credentials before saving them to PostgreSQL. Keep the encryption key only in server environment secrets, never in the database or git. Do not log decrypted content. Embeddings and operational metadata are not equivalent to encrypted text; explain their residual privacy risk in `docs/SECURITY.md`. Database schema changes go through Alembic migrations only.
7. **One command box and one router.** Every tab has the same command box. The router classifies into the explicit intent table; it does not execute integrations or answer the request. Slash commands bypass the LLM. Ambiguous messages return at most two grounded choices; unclear input gets a short clarification. Parse dates in code, in IST, never in the LLM. Evaluate the router before building task handlers.
8. **FIND.** `find_file` returns ranked document/email/note rows without an LLM answer call. `ask_docs` may answer only from retrieved passages; at most eight passages go to the answer model. Show an answer only after code verifies that citation IDs belong to the retrieved set and each quote is an exact substring of the cited passage. Otherwise the entire answer must be exactly `Not found in the documents provided.`—no extra text, advice or suggestions.
9. **REMIND.** Nexus is the only source of programme deadlines, plus tasks Shashank creates inside the app. Calendar is read only for showing events in the brief. Every deadline gets a reminder 60 minutes before; the 08:00 IST daily brief includes today's deadlines, events, tasks and overdue items, and Monday's edition adds a no-repeat Week ahead digest. Jobs must be idempotent and protected from duplicate scheduler instances. Never silently drop changed or removed deadlines.
10. **REVISE & PREP.** Build course/term packs from the index and interview packs from Shashank's own material. Keep a stable group order, source links and exact locations. Optional AI key points/talking points each require a verbatim, code-verified citation. If web research is enabled, keep it opt-in and in a clearly separate group; never mix web results into evidence from the user's own documents.
11. **ACTIONS.** Drafts remain inside the app or are copied/opened in a pre-filled compose page for Shashank to send himself. Never call Gmail send or create-draft APIs. Calendar writes happen only after explicit one-time Confirm tied to the exact proposal. Undo may reverse only the event created by that proposal.
12. **Human control and deletion.** Items appear by default. There is no Keep button. Deleting means hiding/dismissing inside this app only; it never deletes or changes Gmail, Drive, Calendar or Nexus content. Show Undo for five seconds and support restoration in Settings. External Calendar creation requires Confirm.
13. **Interface.** Build a responsive, installable PWA for phone and laptop. Tabs: **Today · Find · Revise · Tools**. Phone uses a bottom tab bar; desktop uses a left sidebar. Settings opens from an icon. Every tab has the same command box. Each list item shows only a type icon, short title and at most one small meta value. Tap/click opens a closed-by-default description with source, exact location, quote, links, tags, change history and sync details. Use instant skeletons, stable loading/error/empty states, system light/dark mode, keyboard access and at least 44px touch targets.
14. **Reliability and maintenance.** Work in small isolated steps. Before editing, inspect the repository and run existing tests. After each step run formatter/lint, type-check, unit/integration tests and relevant Playwright tests; fix failures before continuing. Pin dependencies, validate data at boundaries, keep connectors isolated, use bounded retries with backoff, make operations idempotent, scrub logs, avoid unrelated refactors, update `docs/PROGRESS.md`, and commit after each passing step.

#### Requirement conflicts and unknowns that must not be invented

- The Case 4 brief screenshot says “one Telegram interface,” while the component map and the existing decisions in this file specify one PWA interface and explicitly say Telegram is not used. **For the build, follow the component map and the existing decision: PWA only, no Telegram bot.** Record the mismatch in `docs/REQUIREMENTS.md` so it can be addressed transparently in the assessment write-up. Do not silently build a second interface. If Shashank explicitly changes the decision later, treat Telegram as a separately approved scope change.
- Case 4 Task 3's exact wording is not available in the supplied pages. Ask for the exact wording when PROMPT 1 begins. Do not guess its intent or map it to an invented feature.
- Never assume the Nexus URL/access method, Granola plan/API availability, Google Keep availability, embedding provider/model, LLM provider/model, hosting prices, Google OAuth organisation permissions, or Gmail compose URL syntax. Verify current official docs or mark `UNVERIFIED`; ask before consequential steps.
- The architecture diagram's colours distinguish responsibilities. They are not a requirement to reproduce the diagram as the app UI. Create a cohesive product design system instead.

#### UI/UX quality bar (apply in every prompt)

Design this as a calm, premium, fast personal operating system—not an admin template and not a chat clone.

- Build a small design-token system for colour, typography, spacing, borders, radii, elevation, focus rings and motion. Use semantic tokens so light/dark modes stay consistent. Keep the shell visually quiet; use colour mainly for interactions, status, overdue items and source identity.
- Establish clear hierarchy: compact command area; predictable page/section headings; dense but breathable one-line rows; readable source details within the expanded description. Avoid cluttered dashboards, excessive cards, oversized headings, gradients and decorative badges.
- Design for small Android/iPhone widths and laptop widths. No horizontal overflow at 320px, 360px, 390px, tablet widths or 1280–1440px desktop. Respect safe areas, mobile keyboard overlap and desktop hover/focus states.
- Implement distinct initial, loading, partial-results, empty, no-match, permission-missing, source-unavailable, stale-sync, offline, retrying, success, validation-error, confirmation and undo states. Never leave a blank screen or silently swallow an error.
- Use subtle motion and respect `prefers-reduced-motion`. Provide accessible labels, visible focus, logical keyboard order, semantic headings, keyboard-operable details, correct `aria-expanded`, and announced status for Undo and sync errors.
- Apply the one-line rule strictly: row surface = icon + short title + at most one meta value. No snippets or two-line previews. Additional information belongs in the tap-open description.
- Notifications, banners and badges are reserved for genuinely due items or broken systems. Routine infrastructure details belong in Settings.
- Use realistic but clearly labelled development fixtures only in development. Fixtures must never enter production responses or production tables.
- Before declaring a screen done, inspect mobile and desktop screenshots, keyboard-only navigation, contrast, loading/error/empty/offline states and regression tests. Never claim a visual check ran unless it actually ran.

### Build order

| # | Prompt | What you get | Done when |
|---|---|---|---|
| 0 | Foundation | App shell, Google login, design system, the one-line item with tap-to-open description, notifications test | You can log in, switch tabs and receive a test notification |
| 1 | Router | The one command box that understands what you mean | 9 out of 10 ambiguous test messages routed correctly |
| 2 | **Problem 1: FIND** | Search across Drive, laptop, Gmail, Granola, Keep, with AI descriptions and cited answers | 3 cited answers + 3 clean refusals; any file found in under 1 minute |
| 3 | **Problem 2: REMIND** | Nexus deadlines, 8:00 AM daily brief, push 1 hour before each deadline | Test deadline triggers a push at T−60; brief arrives at 8:00 AM |
| 4 | **Problem 3: REVISE & PREP** | Full revision pack per subject or term, and an interview prep pack, in under 1 minute | Pack for one Term 1 subject loads in under 1 minute |
| 5 | Actions | Email drafts (never sent), calendar blocks (only after Confirm), Tools tab | Draft appears and nothing is sent; event created only after Confirm |
| 6 | Go live | Always-on cloud backend, phone app installed, laptop helper running | Everything works with the laptop shut, except new laptop files |

### Decisions already made

| Topic | Decision | Why |
|---|---|---|
| App | One web app that installs on the phone like an app (PWA). Same code on laptop and phone. | No app store needed; push notifications work; one codebase |
| Where it runs | Cloud backend plus a small helper on the laptop | Reminders must fire while the laptop is shut; laptop files only change while it's on |
| Deadlines | **Nexus is the only source** | Your rule |
| Notifications | Show everything. You can delete anything. Not deleted = kept. **No keep button.** | You decide what matters |
| What "delete" means | Hide in this app only. Never deletes anything in Nexus, Gmail, Drive or Calendar. | Safety: one wrong swipe can't destroy real data |
| Clutter | Each item shows **one line**. Source and details live in its **description, which opens on tap**. | Minimal UI |
| Answers | Every answer has a source (inside the description). No source means the reply is exactly *"Not found in the documents provided."* | Case 4 rule; no made-up answers |
| Email | Drafts only. **Never sends.** | Failure risk |
| Calendar | Writes only after you tap **Confirm** | Failure risk |
| Google access | Gmail read-only, Drive read-only, Calendar events read and write | Narrowest access that does the job (Case 4) |
| Daily brief | 8:00 AM IST every day; the Monday edition adds "Week ahead" | Your rule + Case 4's Monday digest |
| Deadline reminder | Push notification 60 minutes before each deadline | Your rule |
| Telegram | **Not used.** The app is the only interface. | Your decision |
| Data safety | **Cloud, locked down.** Text is encrypted by the app before it's saved, the key is never stored in the database, only your Google account can log in, and "Delete all my data" takes one click. | Search works from the phone anytime and reminders never miss, while a database leak alone exposes no readable text |

### Open questions

Fill these in now if you can. Claude Code is told to ask for any blank answer when it reaches that step.

| # | Question | Needed in | Your answer |
|---|---|---|---|
| Q1 | **Nexus:** web address; how you log in (MESA Google login or a separate password); does it have a calendar export or send email notifications? | Prompt 3 | |
| Q2 | **Phone:** Android or iPhone? (iPhone notifications need iOS 16.4+ and "Add to Home Screen". Sharing a WhatsApp message straight into the app works on Android only.) | Prompt 0 | |
| Q3 | **AI API keys** you have or will buy: Anthropic (Claude)? OpenAI? Voyage? Other? | Prompt 0 | |
| Q4 | Can you create a **Google Cloud project inside the MESA organisation** so the app can be "Internal"? (If unsure, try it in Prompt 0.) | Prompt 0 | |
| Q5 | **Drive:** whole Drive, or only specific folders? Which ones? Include "Shared with me"? | Prompt 2 | |
| Q6 | **Laptop folders** to include (full paths, e.g. `C:\Users\...\MESA`) | Prompt 2 | |
| Q7 | **Gmail:** index from which date? (Suggested: your programme start date) | Prompt 2 | |
| Q8 | **Granola plan:** Basic (free), Business or Enterprise? | Prompt 2 | |
| Q9 | **Google Keep:** needed? (Works only if MESA's admin allows it) | Prompt 2 | |
| Q10 | **Your 6 real test questions for FIND:** 3 that your files answer (and which file answers each) + 3 that nobody can answer | Prompt 2 | |
| Q11 | **Your AI tools** for the Tools tab: name and link for each | Prompt 5 | |
| Q12 | **Case 4 Task 3:** its exact wording from your brief (the pages shared here don't show it) | Prompt 1 | |
| Q13 | **Hosting budget** per month: ₹0, or up to ₹___ | Prompt 6 | |
| Q14 | "Business" and "Ilink" from your original list: what are they? | Later | |

---

## Part B: Shared brief (PROMPT 0 saves this as `CLAUDE.md`)

**Claude Code:** copy everything between the two `~~~` lines below into `CLAUDE.md` at the repo root, exactly as written. Claude Code reads `CLAUDE.md` automatically; re-read it at the start of every prompt anyway.

~~~markdown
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
~~~

---

## Part C: The prompts

---

### PROMPT 0: Foundation

#### ROLE
You are a senior full-stack engineer and product designer building a private, single-user app for one person. You care about clean architecture, security and a calm, minimal interface. You work in small tested steps, you explain each step in one plain-English line, and you never guess.

#### CONTEXT
- Read Part A and Part B of this file before doing anything.
- The repo is empty except for `docs/BUILD_PROMPTS.md`.
- Shashank is an MBA student, not a full-time developer. He will run commands you give him, so make every command copy-pasteable and correct for his operating system.
- Detect the operating system yourself before writing any command or script.
- This prompt builds only the skeleton: project structure, Google sign-in with token storage, the design system, the item row with its tap-to-open description, delete + Undo, the PWA, and a test push notification. **No data integrations yet.**
- Case 4 requires one OAuth consent screen covering Gmail, Drive and Calendar.
- Google rule to warn about (check the current Google docs and confirm): if an OAuth app has user type **External** and publishing status **Testing**, Google issues refresh tokens that expire after 7 days. Sync would silently stop every week. A project inside the MESA Google Workspace organisation can use user type **Internal**, which avoids this.

#### TASK

**Ask me first** (wait for answers before writing code):
- Q2: Android or iPhone?
- Q3: which AI API providers are available to me? Ask which providers, never ask me to paste secret values.
- Q4: can I create a Google Cloud project inside the MESA organisation? (Give me the steps to check if I don't know.)
- For local development, do I have Docker installed? (Decides a local Postgres container versus a Neon development branch.)
- Confirm that v1 follows the component map: PWA only, not Telegram. State that the Case 4 screenshot mentions Telegram, so the scope difference must be documented; do not add Telegram unless I explicitly change the decision.

**Then, in this order:**

1. **Brief and progress files.** Create `CLAUDE.md` from Part B (verbatim). Create `docs/PROGRESS.md` with a "PROMPT 0: in progress" entry. Create `docs/REQUIREMENTS.md` with confirmed requirements, explicit non-goals, unresolved questions, the component-map-to-Case-4 mapping, and the PWA-versus-Telegram discrepancy.
2. **Git.** Run `git init`. Create `.gitignore` covering at least `.env`, `.env.*` (except `.env.example`), `node_modules/`, `.next/`, `__pycache__/`, `.venv/`, `*.pem`, `*.key` and local database files. Make the first commit.
3. **Folders.** Create `web/`, `api/`, `agent/` and `docs/`. Add a root `README.md` with a one-paragraph description and how to run.
4. **api/ (FastAPI):**
   - App with `GET /health` returning `{"status":"ok"}`.
   - Settings via `pydantic-settings` reading `.env`. Create `.env.example` listing every variable name with a one-line comment and no values.
   - SQLAlchemy plus Alembic. Connect to Postgres (local Docker container, or a Neon dev branch, per my answer). Enable the `vector` (pgvector) extension in the first migration.
   - First migration creates these tables (only these):
     - `oauth_tokens`: provider, encrypted refresh token, scopes, expiry, updated_at.
     - `sources`: type (gmail / drive / calendar / keep / nexus / granola / laptop), enabled, last_sync_at, last_error, last_error_at.
     - `items`: id, kind (deadline / event / file / answer / task / note / draft / brief), source_type, source_id, title (encrypted), meta, due_at, payload (encrypted text containing the JSON shown in the description), dismissed_at, created_at, updated_at. Unique on (source_type, source_id).
     - `push_subscriptions`: endpoint, keys, device label, created_at.
     - `settings`: key, value (JSONB).
   - Item endpoints: list items, dismiss (sets `dismissed_at`), restore (clears it), list dismissed.
5. **Google sign-in:**
   - Write `docs/GOOGLE_SETUP.md`, step-by-step with exact menu names, for: creating the Google Cloud project (Internal if Q4 is yes); enabling the Gmail API, Google Drive API and Google Calendar API (Keep API comes later, in PROMPT 2, only if Q9 is yes); configuring the OAuth consent screen with exactly the scopes in `CLAUDE.md`; creating a "Web application" OAuth client; adding the localhost redirect URI; and putting the Client ID and Client Secret into `.env`.
   - Implement the OAuth 2.0 web flow requesting all scopes from `CLAUDE.md` (except Keep) on one consent screen, with offline access so a refresh token is returned.
   - Allow only `ALLOWED_EMAIL`. Any other account gets 403 and nothing is stored.
   - Create `api/crypto.py` with `encrypt(text) -> str` and `decrypt(token) -> str` using `cryptography` (Fernet) with `DATA_ENCRYPTION_KEY` from `.env`. Every encrypted field listed in the `CLAUDE.md` "Data safety model" goes through these two functions. Give me the exact command to generate the key, and tell me to keep a copy in my password manager: if the key is lost, encrypted data cannot be recovered.
   - Encrypt refresh tokens with `api/crypto.py` before saving.
   - Create `docs/SECURITY.md` describing the data safety model in plain English: what is stored, what is encrypted, where the key lives, and how "Delete all my data" works.
   - Session cookie: Secure (when on HTTPS), HttpOnly, SameSite=Lax.
6. **web/ (Next.js + Tailwind + shadcn/ui):**
   - App shell with tabs **Today · Find · Revise · Tools** (bottom bar on phone widths, left sidebar on laptop widths) and a Settings icon.
   - Treat the reference diagram as architecture, not as a UI screenshot. Create a premium, calm visual system with documented semantic tokens and restrained neutral colours plus one purposeful accent palette. Maintain excellent contrast in light and dark mode; avoid template-like dashboards, decorative gradients, excessive cards and decorative badges.
   - Command box at the top of every tab. In this prompt it is a non-functional placeholder: typing and pressing Enter shows the one line "Router comes in PROMPT 1".
   - `ItemRow` component: surface = type icon + title + one meta; tap or click toggles `ItemDescription` (closed by default, smooth open and close, keyboard accessible, `aria-expanded` set correctly).
   - Delete: swipe left on touch devices; trash icon on hover with a mouse. Both call dismiss and show an Undo toast for 5 seconds; Undo calls restore.
   - Empty states for each tab (one short line, no illustrations).
   - Light and dark mode follow the system.
   - Clearly labelled **fixture data** (only in development) so the UI can be seen: 3 deadlines, 2 events, 3 files, 1 answer. Fixtures never touch the real database tables in production.
7. **PWA and notifications:**
   - Web app manifest (name "Chief of Staff", short name "CoS", icons, theme colour) and a service worker.
   - Web Push with VAPID keys. Give me the command to generate them; store them in `.env`.
   - Settings → Notifications: "Enable notifications" (subscribes this device) and "Send test notification".
   - Push to the phone needs HTTPS. Plain `http://<laptop-ip>` on the phone is not a secure context, so service workers and push won't work there. Say this clearly. Phone testing happens in PROMPT 6, or earlier through an HTTPS tunnel if I ask for one.
8. **Settings screen:**
   - Connected sources, each as one line (name + status dot); details such as last sync and last error open in the description.
   - Connect / disconnect Google.
   - Deleted items (restore).
   - Notifications (from step 7).
   - "Delete all my data" (see `CLAUDE.md` Data safety model), with type-DELETE confirmation.
9. **Tests:**
   - api (pytest): `/health`; allowlist rejects a different email; encrypt/decrypt round-trip; an encrypted field is unreadable in a raw database query; dismiss then restore; dismissed items excluded from the default list; "Delete all my data" empties the tables.
   - web (Playwright): app loads; tabs switch; an ItemRow opens and closes its description on click; delete shows Undo; Undo restores the row.
10. **One command to run everything locally** (for example `make dev`, or a script for my OS), documented in `README.md`.
11. **Update `docs/PROGRESS.md`** and commit.

#### RULES
- Every rule in `CLAUDE.md` applies.
- Do not build any data integration (Gmail reading, Drive reading, Calendar reading, Nexus, Granola, laptop) in this prompt.
- Do not request any scope that is not in the `CLAUDE.md` table.
- The surface of every list shows one line per item. Details go only in the description.
- No placeholder text such as "Lorem ipsum" in the UI; use clearly labelled fixtures.
- If a step fails twice, stop and explain instead of trying random fixes.

#### OUTPUT
- Working app on `localhost`.
- Files: `CLAUDE.md`, `README.md`, `docs/PROGRESS.md`, `docs/REQUIREMENTS.md`, `docs/GOOGLE_SETUP.md`, `.env.example`.
- A short report to me covering:
  - what was built
  - how to run it
  - test results (pass/fail counts)
  - UNVERIFIED items
  - open questions

**Done when:**
- [ ] I can sign in with my MESA Google account; any other account is refused.
- [ ] One Google consent screen shows Gmail read-only, Drive read-only and Calendar events.
- [ ] Tabs switch; each ItemRow shows one line and opens its description on click.
- [ ] Swipe or trash deletes an item; Undo brings it back; Settings → Deleted items can restore it.
- [ ] At 320px, 360px, 390px and desktop width, there is no horizontal overflow; mobile bottom navigation and desktop sidebar behave correctly.
- [ ] Keyboard-only navigation, visible focus, reduced-motion preference and 44px minimum touch targets are checked.
- [ ] Loading, empty, error and offline states have been checked; no screen is blank or dependent on unlabelled fixture data.
- [ ] "Send test notification" shows a notification on my laptop.
- [ ] All api and web tests pass; everything is committed; `docs/PROGRESS.md` is updated.

#### EXAMPLES

**ItemRow for a file.** Surface (one line):
```
📄  Shashank_CV_v3.pdf                     edited 12 Oct
```
Description (opens on tap):
```
Where      Google Drive › Placements › Shashank_CV_v3.pdf
About      One-page CV with education, work experience and projects. (AI description)
Tags       CV · placements
Modified   12 Oct 2026, 9:14 PM
[ Open in Drive ↗ ]
```

**ItemRow for a deadline.** Surface:
```
⏰  Case 4 submission                      Fri · 5:00 PM
```
Description:
```
Course     AI and its Applications
Source     Nexus › AI and its Applications › Case 4 ↗
Reminder   Fri · 4:00 PM (1 hour before)
History    First seen 20 Oct · moved from Thu to Fri on 22 Oct
```
(These are illustrative fixtures, not real data.)

---

### PROMPT 1: The Router (the one command box)

#### ROLE
You are an AI engineer who specialises in intent classification and evaluation. You build classifiers that are boringly reliable, you measure before you trust, and you prefer asking one quick clarifying question over guessing.

#### CONTEXT
- Read `CLAUDE.md` and `docs/PROGRESS.md`. PROMPT 0 is complete.
- Case 4 says: *"The router classifies every incoming message into one of six tasks. Test it on ten ambiguous messages before you build anything behind it. A wrong router makes every task feel broken, and you will debug the wrong thing."*
- The command box in the app is the only door. There is no Telegram bot; do not build one.
- The app has more intents than Case 4's six tasks. Each Case 4 task maps to one or more app intents (table below).
- Case 4 Task 3 is **unknown** (Q12). Do not invent it. Ask me, then add the mapping.

**Intents:**

| Intent | Meaning | Example | Case 4 task | Built in |
|---|---|---|---|---|
| `find_file` | Locate a file, note or email | "where's my CV" | Task 1 | PROMPT 2 |
| `ask_docs` | A question answered from his own documents, with a source | "what discount rate did we use in the FSA model" | Task 1 | PROMPT 2 |
| `whats_due` | Deadlines and what's coming up | "what's due this week" | Task 2 | PROMPT 3 |
| `brief` | Today's brief or the weekly digest | "what's my day" | Task 6 | PROMPT 3 |
| `capture_task` | Add a task or reminder inside the app | "remind me to email Prof tomorrow 10am" | — | PROMPT 3 |
| `revise` | Revision pack for a subject or term | "revise term 1 accounting" | — | PROMPT 4 |
| `interview_prep` | Interview prep pack | "prep me for Thursday's interview" | — | PROMPT 4 |
| `draft_reply` | Write an email reply (draft only) | "reply to Prof saying I'll submit Monday" | Task 4 | PROMPT 5 |
| `schedule` | Create a calendar block (after Confirm) | "block Sat 10 to 12 for revision" | Task 5 | PROMPT 5 |
| `open_tool` | Open one of his own AI tools | "open the cricket optimizer" | — | PROMPT 5 |
| `unclear` | Can't tell, even with alternatives | "hmm" | — | PROMPT 1 |

#### TASK

**Ask me first:**
- Q12: Case 4 Task 3 wording.
- Which LLM provider and model the router should use (from my Q3 keys).

**Then:**

1. **Typed output schema** (Pydantic model `RouterResult`), returned as JSON:
   ```json
   {
     "intent": "find_file | ask_docs | whats_due | brief | capture_task | revise | interview_prep | draft_reply | schedule | open_tool | unclear",
     "ambiguous": true,
     "alternatives": ["whats_due"],
     "entities": {
       "query": "FSA",
       "course": null,
       "term": null,
       "datetime_text": null,
       "person": null,
       "tool_name": null
     },
     "reason": "one short sentence"
   }
   ```
   - `alternatives` has at most 2 intents and is filled only when `ambiguous` is true.
   - `datetime_text` is copied from the message as written. Date parsing happens later, in IST, in code, not in the LLM.
2. **Classifier** in `api/router.py`:
   - One LLM call, temperature 0, with the intent table and the few-shot examples below in the system prompt.
   - Validate the output against `RouterResult`. If validation fails, retry once. If it fails again, return `unclear`.
   - If the message starts with a slash command (`/find`, `/due`, `/brief`, `/task`, `/revise`, `/prep`, `/draft`, `/schedule`, `/tool`), route directly without calling the LLM.
3. **Endpoint:** `POST /api/command` with `{ "text": "..." }`. Returns the `RouterResult` plus the handler's response. In this prompt every handler is a stub returning one line: "<intent> comes in PROMPT X".
4. **UI behaviour:**
   - `ambiguous = true`: show 2 small chips under the command box, e.g. **Find FSA files** · **FSA deadlines**. One tap picks.
   - `unclear`: show one line, "Did you mean to find something, check deadlines or plan something?", with 3 chips.
   - Never show the JSON or the reason on the surface. In development only, the reason may appear inside a description.
5. **Evaluation:**
   - `api/eval/router_cases.yaml` holds the 14 cases from EXAMPLES, plus at least 5 of my own messages (ask me for them).
   - `python -m api.eval.router` prints a table (message, expected, got, pass/fail), the accuracy, and the median latency.
   - **Gate:** at least 9 out of 10 on the ambiguous set, and every non-ambiguous case correct. If the gate fails, improve the prompt and examples and re-run. Do not move on.
6. **Tests:** pytest for schema validation, the retry-then-unclear path, slash-command routing and chip rendering (Playwright).
7. **Update `docs/PROGRESS.md`** with the eval table, then commit.

#### RULES
- The router only classifies. It never executes an action, never calls Gmail, Drive, Calendar or Nexus, and never answers the question itself.
- No intents beyond the table without my approval.
- Dates and times are parsed in code with the IST timezone, never by the LLM.
- Show me the eval table before declaring done.
- Every rule in `CLAUDE.md` applies.

#### OUTPUT
- `api/router.py`, `api/eval/router_cases.yaml`, the eval script, `POST /api/command`, chips in the UI, tests.
- Report: the eval table, accuracy, median latency, failures and what was changed to fix them.

**Done when:**
- [ ] Eval: at least 9/10 on the ambiguous set, every clear case correct, including my own messages.
- [ ] Ambiguous messages show 2 chips; unclear messages show the clarifying line.
- [ ] Every intent reaches its stub handler.
- [ ] All tests pass; committed; `docs/PROGRESS.md` updated.

#### EXAMPLES

Test cases. The expected intent is first; the reason explains the trap.

| # | Message | Expected | Why |
|---|---|---|---|
| 1 | "FSA" | `find_file`, ambiguous, alt `whats_due` | One word could be files or deadlines, so show chips |
| 2 | "FSA report due?" | `whats_due` | Asks about a deadline |
| 3 | "FSA ratios sheet" | `find_file` | Names a file |
| 4 | "what growth rate did I assume in the FSA model" | `ask_docs` | A question whose answer is inside a document |
| 5 | "remind me to submit FSA tomorrow 9am" | `capture_task` | "Remind me" is a task, not a calendar block |
| 6 | "block 2 hours tomorrow for FSA" | `schedule` | "Block" means a calendar event |
| 7 | "reply to the FSA email saying I'll send it tonight" | `draft_reply` | Asks for a reply |
| 8 | "interview Thursday, get me ready" | `interview_prep` | Not `schedule`: he wants preparation, not a calendar entry |
| 9 | "what's today looking like" | `brief` | Asks for the day overview |
| 10 | "go through everything from term 1 marketing" | `revise` | Gather a subject's material |
| 11 | "my CV" | `find_file` | Names a file |
| 12 | "open the cricket optimizer" | `open_tool` | Opens one of his tools |
| 13 | "did the case 4 deadline change?" | `whats_due` | Deadline status |
| 14 | "what did the professor say about pricing in yesterday's meeting" | `ask_docs` | Answer lives in meeting notes (Granola) |

These are illustrative. Shashank adds at least 5 real messages of his own.

---

### PROMPT 2: Problem 1, FIND (any file, note or answer in under 1 minute)

#### ROLE
You are a search and retrieval (RAG) engineer obsessed with two things: finding the right document fast, and refusing to answer when the documents don't contain the answer. You treat a confident wrong answer as the worst possible bug.

#### CONTEXT
- Read `CLAUDE.md` and `docs/PROGRESS.md`. PROMPTs 0 and 1 are complete. The router already sends `find_file` and `ask_docs` to stub handlers; this prompt replaces those stubs.
- **The problem:** Shashank's files are spread across Google Drive, his laptop, Gmail, Granola and maybe Google Keep. Finding one file often takes 15+ minutes, and sometimes he never finds it. **Target: under 1 minute, with the source.**
- **Case 4, Task 1 rules (must pass):**
  - "3 correct cited answers + 3 clean refusals: the only passing threshold. Not 3 answers. Not 3 refusals. Both."
  - "Every answer carries its source: document name and the specific location within it. No citation means no answer."
  - Refusal is exactly one line: `Not found in the documents provided.` Not a hedge, not a paragraph.
  - **Presence** (Case 4 definition): the answer is "genuinely present" only when it is directly and specifically answerable from the retrieved passages. Not vaguely related. Not implied. Implement it as a structured prompt with a typed boolean output.
- **Case 4 reading:** the `rank_bm25` library README (dorianbrown/rank_bm25), specifically `BM25Okapi` initialisation and `get_scores()`. Use that library for keyword scoring.
- **Two kinds of requests:**
  - `find_file`: "where is X". Return document rows, fast, **no LLM call needed**.
  - `ask_docs`: a question. Retrieve passages, run the presence check, return a cited answer or the refusal.
- **AI descriptions:** each document gets a 1–2 line description and tags written by the AI, stored only in this app's index, so Shashank can search by meaning ("the hospital ratio sheet I made") and not just by file name.
- **Granola** (check current Granola docs; these points are UNVERIFIED until checked):
  - It has an official MCP server, which uses OAuth and is interactive, so it isn't built for unattended background sync.
  - It has a REST API with API keys on Business and Enterprise plans.
  - On the free Basic plan, MCP reportedly covers only about the last 30 days of personal notes and no transcripts.
- **Google Keep** (check current Google docs; UNVERIFIED): the Keep API is for enterprise Google Workspace accounts and usually needs admin setup. It may be blocked for Shashank's account.
- **Drive export facts** (check current Google docs and confirm):
  - Google Sheets exported as CSV gives only the first sheet. Export Sheets as `.xlsx` and read every sheet.
  - Export Google Docs as `.docx` and Google Slides as `.pptx` so headings and slide numbers survive.
  - Exported files have a size limit. Confirm the current limit from Google's docs and handle files over it gracefully.

#### TASK

**Ask me first:**
- Q5: which Drive folders, and whether to include "Shared with me".
- Q6: which laptop folders (full paths).
- Q7: Gmail start date.
- Q8: Granola plan.
- Q9: Google Keep, yes or no.
- Q10: my 6 test questions (3 answerable, with the file that answers each; 3 unanswerable).
- Which embedding provider and model (from my Q3 keys). Before asking, list the options available with my keys.
- Whether to OCR scanned PDFs (PDFs with no text layer). Default: no in v1; list them in Settings as "Needs OCR".

**Step A: Connectors.** One module per source in `api/sources/`, all with the same interface:
```
list_changed(since) -> list[DocumentRef]       # new, changed and deleted documents since last sync
fetch_passages(doc) -> list[Passage]            # text split into passages, each with an exact location
```
- **Drive** (`drive.readonly`):
  - Only the folders from Q5.
  - Incremental sync using Drive's change tracking or `modifiedTime`; pick one and confirm it in the docs.
  - Native Google files: Docs → `.docx`, Sheets → `.xlsx`, Slides → `.pptx`, then parse.
  - Uploaded files: PDF, DOCX, PPTX, XLSX, TXT, MD and CSV, downloaded and parsed.
  - Store the file's `webViewLink` for "Open in Drive".
- **Gmail** (`gmail.readonly`):
  - Messages since the Q7 date.
  - Store: subject, from, to, date and thread ID.
  - Plain-text body. Strip quoted earlier replies and long signatures where it can be done reliably; if not, keep the full text.
  - Attachments: extract text from PDF/DOCX/PPTX/XLSX under a size cap (default 20 MB; tell me if you change it). Store only the extracted text, never the raw file.
  - Build an "Open in Gmail" link from the thread or message ID. **Verify** that the link format opens the right thread before relying on it.
- **Laptop helper** (`agent/`):
  - Scans the Q6 folders and extracts text locally.
  - Sends passages and metadata to `POST /api/agent/ingest` over HTTPS with its device token. Sends deletions too.
  - First run does a full scan. After that, it watches for changes with the `watchdog` library plus a rescan every 30 minutes.
  - "Open" for a laptop file opens it on the laptop. On the phone, the description shows the full path and says "On your laptop".
- **Granola** (per Q8):
  - Business or Enterprise: use the REST API with an API key (encrypted at rest).
  - Basic: stop and explain my options. Do not use unofficial or reverse-engineered methods without my explicit OK.
- **Google Keep** (per Q9): add the `keep.readonly` scope, enable the Keep API and try it. If Google refuses (unsupported account or missing admin permission), disable the source, show "Not available on this account" in Settings, and continue. Never block the rest of the prompt on Keep.

**Step B: Parsing and passages with exact locations.**

| Type | Passage boundary | Location format |
|---|---|---|
| PDF | per page | `p. 7` |
| DOCX / Google Doc | per heading section, then paragraphs | `Section "Valuation" › para 3` |
| PPTX / Google Slides | per slide | `Slide 12` |
| XLSX / Google Sheet | per sheet, in row blocks | `Sheet "Ratios", rows 2–40` |
| TXT / MD / CSV | per heading or line block | `lines 120–160` |
| Email | per message | `Email "<subject>" · <sender> · <date>` |
| Granola | per meeting section | `Meeting "<title>" · <date> › <section>` |
| Keep | per note | `Note "<title>" · <date>` |

- Passages are about 300–500 tokens with about 50 tokens of overlap. They never cross a page, slide or sheet boundary.
- Use well-maintained parsers: `pdfplumber` or `PyMuPDF` for PDF, `python-docx`, `python-pptx`, `openpyxl`. Pin versions.
- A parsing failure on one file never stops the sync. Log it (file name only, no content) and list it in Settings → Sources → description, under "Couldn't read".

**Step C: AI description per document** (one LLM call per new or changed document, not per passage).
- Input: the title plus the first ~2,000 characters of text.
- Output (typed JSON): `{"description": "1–2 sentences", "doc_type": "...", "course": null, "term": null, "project": null}`.
- `doc_type` is one of: `cv`, `pre_read`, `case_brief`, `session_notes`, `slides`, `assignment`, `submission`, `data_sheet`, `email`, `meeting_notes`, `personal_note`, `other`.
- **Grounding rule:** describe only what the text shows. If the course, term or project is not clear from the text or title, return `null`. Never guess.
- Stored encrypted in the index only. **Never written back to Drive, Gmail or any source.**
- Regenerate only when the content hash changes.
- Settings → "Fix tags" lets Shashank correct a document's course, term or project. His corrections win and are never overwritten by the AI.

**Step D: Index (Alembic migration).**
- `documents`: id, source_type, source_id, title (encrypted), path (encrypted), link, mime, modified_at, content_hash, ai_description (encrypted), doc_type, course, term, project, tags_locked (boolean), dismissed_at, created_at, updated_at. Unique on (source_type, source_id).
- `passages`: id, document_id, location, text (encrypted), embedding (`vector(<dim of chosen model>)`), position.
- An index on embeddings suited to the corpus size; confirm the pgvector index type and settings from its docs.
- **BM25:** `BM25Okapi` built in memory over tokenised passages (title + AI description included in each passage's tokens for that document).
  - Tokeniser: lowercase; split on non-alphanumerics; keep numbers; no stemming in v1.
  - Rebuild after each sync and on startup.
  - Report index size and rebuild time in `docs/PROGRESS.md`.

**Step E: Hybrid search.**
1. BM25 top 50 and vector top 50.
2. Merge with Reciprocal Rank Fusion: `score = Σ 1 / (60 + rank)`.
3. `find_file`: group results by document and return the top 10 documents. Boost title and AI-description matches. No LLM call.
4. `ask_docs`: take the top 8 passages and go to Step F.
- Filters (source, doc_type, course, term, date) sit behind one "Filter" icon. Nothing extra on the surface.

**Step F: Presence check and answer** (one structured LLM call).
- Schema (Pydantic, typed):
  ```json
  {
    "present": true,
    "answer": "string or null",
    "citations": [{"passage_id": "string", "quote": "exact words copied from that passage"}]
  }
  ```
- System prompt (use as written, adjusting only formatting):
  > You check whether the passages below directly and specifically answer the user's question.
  > Set "present" to true ONLY if at least one passage states the answer explicitly.
  > Set "present" to false if the passages are only related, only imply the answer, would need outside knowledge, would need guessing, or would need you to combine facts in a way the passages do not state.
  > If "present" is true: write the answer in at most 2 sentences, using only facts in the passages. Add one citation per fact. Each "quote" must be copied character-for-character from the passage, 5 to 40 words long.
  > If "present" is false: set "answer" to null and "citations" to [].
  > Return JSON only.
- **Post-check in code (mandatory; never skip):**
  1. `present` is true.
  2. There is at least 1 citation.
  3. Every `passage_id` is one of the retrieved passages.
  4. Every `quote` is an exact substring of that passage's text, after normalising whitespace and curly/straight quotes only.
  - If any check fails, the response is the refusal.
- **Refusal:** the surface shows exactly `Not found in the documents provided.` with no description, no suggestions and no "did you mean". Nothing else.
- **Answer:**
  - Surface: the answer, at most 2 sentences.
  - Description: for each citation, the document name, location, quote and an open link.

**Step G: Find tab UI.**
- Command box at the top. Results as `ItemRow`s:
  - File rows: icon by type, title, modified date.
  - Answer row: the answer sentence on the surface; sources in the description.
- Recent searches: last 5, shown only when the box is focused and empty.
- Skeleton rows appear instantly; results stream in.
- Empty result for `find_file`: one line, `Nothing matched "<query>".`

**Step H: Sync schedule** (in-process scheduler; it moves to the always-on host in PROMPT 6).
- Drive and Gmail: every 15 minutes.
- Granola: every 60 minutes.
- Keep: every 60 minutes.
- Laptop: on change.
- Settings shows each source as one line with a status dot; last sync, counts and errors are in the description.

**Step I: Evaluation.**
- `api/eval/find_cases.yaml` holds my Q10 questions:
  - 3 answerable, each with the expected document and location.
  - 3 unanswerable, each expecting the exact refusal string.
- `python -m api.eval.find` prints pass/fail per case and the overall result.
- **Gate: 6/6.** A case passes only if:
  - Answerable: the answer is correct AND the citation points to the expected document and location.
  - Unanswerable: the output is exactly the refusal string.
- **Speed test:** 10 `find_file` lookups for files I name (ask me for 10). Report the end-to-end time for each. **Target: every one under 1 minute; aim for under 3 seconds.**
- Tests (fixtures only, no live calls):
  - each parser produces correct locations
  - RRF merge order
  - post-check rejects a made-up quote
  - post-check rejects a citation to a passage that wasn't retrieved
  - refusal string is exact
  - a deleted source file disappears from results
  - dismissed documents are hidden

#### RULES
- `ask_docs` answers **only** from retrieved passages. Never from the model's own knowledge. No exceptions.
- Never show an answer that failed the post-check.
- Never write anything back to any source. Read-only everywhere.
- Never send more than 8 passages to the LLM per question. Never send whole documents (except the first ~2,000 characters for the AI description).
- One broken file or one broken source never stops the others.
- Every rule in `CLAUDE.md` applies, including encryption of text fields.

#### OUTPUT
- Connectors, parsers, index, hybrid search, presence check, Find tab, eval scripts, tests.
- Report:
  - number of documents and passages per source
  - files that couldn't be read
  - eval table (6 cases)
  - speed test table (10 lookups)
  - UNVERIFIED items (Granola, Keep, Drive limits)

**Done when:**
- [ ] Find eval passes 6/6: 3 correct cited answers + 3 exact refusals.
- [ ] All 10 speed-test files are found, each in under 1 minute.
- [ ] Every answer's description shows document name + exact location + quote + open link.
- [ ] Settings shows each source's status; failures don't break other sources.
- [ ] All tests pass; committed; `docs/PROGRESS.md` updated.

#### EXAMPLES

**`find_file`: "my CV"**
```
📄  Shashank_CV_v3.pdf                     edited 12 Oct
📄  Shashank_CV_v2.pdf                     edited 28 Sep
✉️  "Updated CV attached" · Placement Cell   3 Oct
```
Description of row 1:
```
Where      Google Drive › Placements › Shashank_CV_v3.pdf
About      One-page CV covering education, work experience and projects.
Type       CV
[ Open in Drive ↗ ]
```

**`ask_docs`, answer present** (illustrative passage, not real data):
- Question: "What is the word limit for the case write-up?"
- Retrieved passage (`p. 2` of `Case_Brief.pdf`): "The write-up must not exceed 1,500 words, excluding exhibits."
- Model output: `{"present": true, "answer": "1,500 words, excluding exhibits.", "citations": [{"passage_id": "p_812", "quote": "The write-up must not exceed 1,500 words, excluding exhibits."}]}`
- Post-check: the quote is an exact substring, so the answer is shown.
```
Surface:      1,500 words, excluding exhibits.
Description:  Case_Brief.pdf · p. 2
              "The write-up must not exceed 1,500 words, excluding exhibits."
              [ Open in Drive ↗ ]
```

**`ask_docs`, related but not present (must refuse):**
- Question: "What discount rate did we finally use?"
- Passage: "We discussed whether to use 11% or 12% as the discount rate."
- Correct output: `present: false`, because the passage doesn't say which was chosen.
- Surface: `Not found in the documents provided.`

**`ask_docs`, made-up quote (post-check must catch it):**
- Model returns a quote that does not appear in the passage.
- Post-check fails, so the surface shows `Not found in the documents provided.`

**Refusal test ideas** if Shashank needs inspiration (he should use his own):
- "What final grade will I get in this course?" (nobody can know yet)
- "Which company will make me an offer?" (nobody can know)
- "What did the professor say in a class that was never recorded or written down?" (not in any document)

---

### PROMPT 3: Problem 2, REMIND (Nexus deadlines, 8:00 AM brief, 1-hour reminders)

#### ROLE
You are a backend engineer who builds scheduling and notification systems that never miss and never double-fire, plus an integration engineer who inspects an unknown system carefully before touching it.

#### CONTEXT
- Read `CLAUDE.md` and `docs/PROGRESS.md`. PROMPTs 0–2 are complete. This prompt replaces the stubs for `whats_due`, `brief` and `capture_task`.
- **Nexus is the single source of truth for deadlines.**
  - Not Gmail, not Google Calendar, not verbal announcements.
  - Deadlines come only from Nexus, plus tasks Shashank adds himself.
- **Nexus is unknown to you.** It is MESA's course portal (pre-reads, deadlines, course material). You don't know its URL, how login works, or whether it has an API. Investigate before building, and get approval for the access method.
- **Shashank's rules:**
  - Show every reminder. He deletes what he doesn't want. Anything not deleted stays. No keep button.
  - Delete = hide in the app only. It never touches Nexus. A deleted deadline gets no more reminders.
  - Daily brief at **8:00 AM IST, every day**.
  - A push notification **60 minutes before every deadline**.
- **Case 4:** "1 Monday digest, automated at 8am, nothing repeated from the previous week." The Monday 8:00 AM brief is that digest: it adds a "Week ahead" section and follows the no-repeat rule below.
- Google Calendar is read in this prompt only to show today's events (classes, meetings) in the brief. Writing to Calendar is PROMPT 5.
- Push notifications use the Web Push setup from PROMPT 0.
- All times are stored in UTC and displayed in IST. IST has no daylight saving.

#### TASK

**Ask me first:**
- Q1: Nexus URL, how I log in, whether it has calendar export or sends notification emails.
- For a deadline with a date but no time: when should the reminder fire? Propose a default and wait for my answer.
- What should the brief cover beyond today? Propose: "Today" plus "Next 3 days", plus "Week ahead" on Mondays. Wait for my answer.

**Step A: Nexus investigation. Read only; build nothing that touches Nexus until I approve.**
Write `docs/NEXUS.md` covering, in this order of preference:
1. Is there an official API or developer documentation?
2. Is there a calendar export (an iCal/ICS feed or a "subscribe to calendar" link)?
3. After logging in, which pages list deadlines and pre-reads, and is the data structured (e.g. a JSON request the page itself makes) or only HTML?
4. Does Nexus send email notifications for new or changed deadlines? Note these only as a cross-check, never as the source.

For each option, give how stable it is, what credentials it needs, how often it can be polled politely, and what breaks if Nexus changes. Recommend one. If logging in through a browser session is needed (e.g. Playwright), explain exactly how the session or credentials will be stored (encrypted, per `CLAUDE.md`), how often it re-logs in, and what happens when login fails. Ask me to confirm that MESA allows automated access. **Wait for my approval before Step B.**

**Step B: Nexus connector** (`api/sources/nexus.py`, the method I approved).
- Fetch every deadline:
  - Nexus ID (or, if none exists, a stable hash of course + title + created date; explain the choice)
  - title
  - course
  - due date and time (parsed timezone-aware, stored UTC)
  - link back to Nexus
  - the description text
- If Nexus lists pre-reads or attached files that can be downloaded with the approved method, pass them to the FIND index from PROMPT 2 as source `nexus`.
- Sync every 15 minutes, and also when the app is opened or the Today tab is pulled to refresh.
- Upsert by ID. Store the history of due-date changes.
- **Changed due date:**
  1. Update the item and add a small "changed" dot on the surface; the full history goes in the description.
  2. Recalculate its reminder.
  3. Push: `Deadline moved: <title> → <new date/time>`.
- **Removed from Nexus:** keep the item, add "Removed on Nexus on <date>" in the description, cancel its reminder, push once: `Removed on Nexus: <title>`.
- **Sync health:** if Nexus sync fails 3 times in a row, push `Nexus sync failing since <time>. Deadlines may be out of date.` Missing deadlines is a kill criterion, so this alert is mandatory.

**Step C: Reminders.**
- Table `reminders`: id, item_id, fire_at (UTC), sent_at, status (`pending` / `sent` / `cancelled`). Unique on (item_id, fire_at).
- For every deadline and every timed task: `fire_at = due_at − 60 minutes`.
- Scheduler job every 5 minutes: send every `pending` reminder with `fire_at <= now` whose item is not dismissed and whose due time hasn't passed. Mark it `sent` in the same transaction. **Never send the same reminder twice.**
- First seen less than 60 minutes before it's due: push immediately.
- Server was down and missed a reminder, and the deadline hasn't passed yet: send it late, adding "(late)". If the deadline has passed, don't send; show the item as overdue.
- Dismissed (deleted) item: cancel its pending reminders. Restored item: recreate them if still in the future.
- Push text: `Due in 1 hour: <title> · <time>`. Tapping opens the Today tab with that item's description open.

**Step D: Daily brief at 08:00 IST.**
- Built from:
  - Nexus deadlines due today
  - Google Calendar events today (read-only)
  - his tasks due today
  - overdue items not dismissed
  - the "coming up" window I approved
- Push at 08:00 IST: `Today: <n> deadlines · <n> events · <n> tasks` (omit any part that's zero; if everything is zero: `Nothing due today.`).
- Saved in a `briefs` table so past briefs can be opened later (Settings → Past briefs).
- **Monday edition** adds "Week ahead" (Monday–Sunday deadlines).
- **No-repeat rule:**
  1. Store the item IDs shown in each Monday's "Week ahead".
  2. Next Monday, don't repeat an item that was already in last Monday's "Week ahead" unless its due date changed (then show it with the changed dot).
  3. Today's items and overdue items always show, because they need action.

**Step E: Today tab.**
- Sections:
  - **Today**
  - **Coming up**
  - **Week ahead** (Mondays only)
  - **Overdue**, at the top in a subtle warning colour, only if non-empty
- Every row is one line, for example `⏰ <title> · 5:00 PM` or `📅 <class> · 10:00 AM`.
- Description: course, source (with link), reminder time, change history, and the "Removed on Nexus" note if any.
- Swipe left or trash icon to delete, with Undo. Pull to refresh.
- `whats_due` from the command box opens this tab, filtered if the message names a course or date.

**Step F: Capturing tasks (`capture_task`).**
- From the command box: "remind me to <x> <when>".
  - Parse `<when>` in code (IST) with a well-maintained date parser.
  - Create a task. If it has a time, give it the same T−60 reminder, plus an at-time push `Now: <title>`; ask me if I want that.
  - Show one line, `Added: <title> · <date time>`, with Undo. No extra confirm: it's inside the app and Shashank deletes what he doesn't want.
  - If the time can't be parsed, create the task without a time and say so in one line.
- **Sharing into the app** (if Q2 is Android): add a Web Share Target to the PWA manifest so text shared from another app (e.g. WhatsApp) opens a "New task" sheet with the shared text, where he can edit the title and time. Check browser support in current docs; it is generally Android Chrome only for installed PWAs (UNVERIFIED until checked).
- On iPhone: he pastes into the command box instead.

**Step G: Tests** (fixtures only, no live Nexus calls in tests).
- Reminder `fire_at` is exactly 60 minutes before, across UTC/IST conversion.
- A reminder is never sent twice, even if two scheduler runs overlap (use a database lock or unique constraint).
- Dismissed item → no reminder. Restored item → reminder recreated if still in the future.
- Changed due date → old reminder cancelled, new one created, "moved" push queued.
- Deadline first seen less than 60 minutes before due → immediate push.
- Monday no-repeat rule.
- Brief text for all-zero and mixed cases.
- Nexus parser against recorded pages or responses saved as fixtures (with personal data removed).

**Step H: End-to-end check (manual, with me).**
- I add a task due 65 minutes from now. The push arrives about 60 minutes before it's due (within the 5-minute job window).
- Trigger a brief manually from Settings ("Send today's brief now") and check it.

#### RULES
- Deadlines come only from Nexus (plus his own tasks). Never create deadlines from Gmail or Calendar.
- Never write to, submit to, or mark anything in Nexus. Read-only.
- Poll Nexus politely: no faster than every 15 minutes, with backoff on errors.
- Never drop a deadline silently. If unsure whether something is a deadline, show it.
- Never double-send a notification.
- Every rule in `CLAUDE.md` applies.

#### OUTPUT
- `docs/NEXUS.md` (investigation and recommendation, then the approved method).
- Nexus connector, reminders, daily brief, Today tab, task capture, Share Target (if Android), tests.
- Report:
  - number of Nexus deadlines found
  - next 5 reminders scheduled (time in IST)
  - test results
  - UNVERIFIED items

**Done when:**
- [ ] Every current Nexus deadline appears on the Today tab with its source link in the description.
- [ ] The test task's T−60 push arrives on time; nothing is sent twice.
- [ ] The 8:00 AM brief arrives (or "Send today's brief now" works) with the right counts; Monday adds "Week ahead".
- [ ] Deleting a deadline hides it and stops its reminders; Undo restores both.
- [ ] Nexus failure alert works (simulate 3 failures).
- [ ] All tests pass; committed; `docs/PROGRESS.md` updated.

#### EXAMPLES

**Notifications:**
```
08:00   Today: 2 deadlines · 3 events · 1 task
16:00   Due in 1 hour: Case 4 submission · 5:00 PM
        Deadline moved: FSA final report → Mon 11:59 PM
        Nexus sync failing since 7:55 AM. Deadlines may be out of date.
```

**Today tab** (illustrative):
```
OVERDUE
⏰  Marketing reflection note               Yesterday · 11:59 PM
TODAY
⏰  Case 4 submission                       5:00 PM
📅  Strategy class                          10:00 AM
✅  Email Prof about extension              12:00 PM
COMING UP
⏰  FSA final report  •                     Mon · 11:59 PM
```
(`•` = the due date changed; the history is in the description.)

**Task capture:**
- "remind me to call the placement cell tomorrow 11am" → `Added: Call the placement cell · Tomorrow 11:00 AM` (Undo), with a reminder at 10:00 AM.
- "remind me to read the strategy pre-read" (no time) → `Added: Read the strategy pre-read · no time set`.

---

### PROMPT 4: Problem 3, REVISE & PREP (everything for a subject or interview in under 1 minute)

#### ROLE
You are a learning-tools engineer and product designer. You build packs that gather a student's own material instantly and in a sensible order. You believe the learning happens when he reads his originals, so anything you generate must point back to them.

#### CONTEXT
- Read `CLAUDE.md` and `docs/PROGRESS.md`. PROMPTs 0–3 are complete. This prompt replaces the stubs for `revise` and `interview_prep`.
- **The problem:** after Term 1, Shashank needs to revise some subjects, and before interviews he needs to prepare. Today, gathering the material takes hours and is sometimes incomplete. **Target: the full pack in under 1 minute.**
- Packs are built from the FIND index (PROMPT 2): documents with `doc_type`, `course`, `term` and `project` tags, Granola meeting notes, emails, his own notes, and the Nexus files indexed in PROMPT 3.
- Tags can be wrong or missing. Settings → "Fix tags" (PROMPT 2) lets him correct them, and his corrections win.
- Nexus may list his courses by term. If the approved Nexus method from PROMPT 3 exposes a course list, use it as the official course and term catalogue.
- Interviews may appear as Google Calendar events (read-only here).
- The same citation rule as FIND applies to anything generated: every generated bullet carries a verbatim quote that the code checks.

#### TASK

**Ask me first:**
- My terms and courses: confirm the catalogue (from Nexus if available, otherwise from tags), and let me correct names or merge duplicates.
- Do I want "Key points" (AI bullets, each cited) at the top of revision packs? Proposed default: yes, collapsed.
- Interview prep: only my own documents, or also a separate, clearly labelled web research section? Proposed default: my documents only.
- Should calendar events with "interview" in the title pre-fill the company? Proposed default: yes, but always shown for me to confirm.

**Step A: Course and term catalogue.**
- Table `courses`: id, term, name, aliases (e.g. "FSA" = "Financial Statement Analysis"), source (`nexus` / `tags` / `manual`).
- Matching from free text ("term 1 accounting") uses the aliases plus fuzzy matching on names. If 2+ courses match, show chips. Never guess silently.
- Settings → Courses: rename, merge, add an alias. Changes affect only this app.

**Step B: Revise tab.**
- Entry: two taps (Term → Course), or from the command box ("revise term 1 accounting").
- Pack header (one line): `<Term> · <Course> · <n> items`.
- Groups, in this fixed order (empty groups hidden):
  1. Key points (if enabled, collapsed, see Step C)
  2. Pre-reads
  3. Case briefs
  4. Session notes (including Granola meeting notes)
  5. Slides
  6. My notes
  7. Assignments & submissions
  8. Emails
  9. Other
- Within each group: ordered by session or week date (oldest first), else by modified date.
- Every row is one line: icon + title + session or week (or date).
- Description: AI description, source location, open link.
- Rows can be deleted (hidden from this pack) with Undo, like everywhere else.
- "Search inside this pack": the command box limits FIND to the pack's documents while the pack is open.

**Step C: Key points (optional, cited).**
- One LLM call over the pack's most relevant passages. Cap the input (e.g. top 20 passages by coverage across sessions) and tell me the cap you chose.
- Output (typed): up to 10 bullets, each `{"text": "...", "passage_id": "...", "quote": "verbatim"}`.
- Same post-check as FIND: each quote must be an exact substring of its passage. Drop any bullet that fails.
- Fewer than 3 bullets survive → don't show the Key points group at all.
- Each bullet is one line on the surface; its quote, document and location are in the description.
- Cache per course; regenerate only when the pack's documents change.

**Step D: Interview prep.**
- Entry: the command box ("prep me for the interview with <company> for <role>"), or a calendar event with "interview" in its title (pre-filled; he confirms).
- If the company or role is missing, ask one line: "Which company and role?"
- Pack groups, in this fixed order:
  1. **My CV:** the most recently modified document with `doc_type = cv`. The description says which version and when it was modified, and lists the other versions.
  2. **Relevant projects:** his project documents ranked by hybrid search against the role and company.
  3. **About <company> in my files:** emails, notes and Granola meetings mentioning the company.
  4. **Past interview notes:** documents tagged or titled as interview notes.
  5. **Talking points** (optional, same cited-bullet rule as Step C, built only from groups 1–4).
  6. **From the web** (only if I enabled it): a separate group, every row with its URL, never mixed with my documents, never used for Talking points.
- Each row: one line; description with source and open link.

**Step E: Speed.**
- First rows appear in under 5 seconds; the complete pack in under 60 seconds (target). Measure both and report them.
- Pre-build and cache a pack for every course. After each sync, rebuild only the packs whose documents changed, so revision packs usually open instantly.
- Interview packs are built on demand (they depend on the company) and cached for 7 days.

**Step F: Tests** (fixtures only).
- Pack groups appear in the fixed order and empty groups are hidden.
- Alias matching ("FSA" finds Financial Statement Analysis); an ambiguous match shows chips.
- Key points: a made-up quote is dropped; fewer than 3 survivors hides the group.
- CV selection picks the latest by modified date.
- Web results never appear outside the "From the web" group.
- Latency measurement runs and is logged.

#### RULES
- Packs contain only Shashank's own documents, except the clearly separated, opt-in "From the web" group.
- Never generate summaries or bullets without a verified verbatim quote.
- Read-only: never move, rename, copy or tag files in Drive or on the laptop. Tags and corrections live only in this app.
- Fixed group order; one line per row; details in descriptions.
- Every rule in `CLAUDE.md` applies.

#### OUTPUT
- Course catalogue, Revise tab, Key points, interview prep, caching, tests.
- Report:
  - courses found per term
  - pack size and time-to-first-row / time-to-complete for 3 courses
  - one interview pack timing
  - UNVERIFIED items

**Done when:**
- [ ] A Term 1 subject pack opens complete in under 1 minute (cached: near-instant).
- [ ] Every Key point and Talking point has a verified quote in its description.
- [ ] Interview prep shows my latest CV first, then projects, company mentions and past notes.
- [ ] All tests pass; committed; `docs/PROGRESS.md` updated.

#### EXAMPLES

**Revision pack** (illustrative):
```
Term 1 · Financial Statement Analysis · 38 items
▸ Key points (7)
PRE-READS
📄  Reading the cash flow statement           Week 2
📄  Ratio analysis primer                     Week 3
SESSION NOTES
🎙  Session 4: Working capital                Week 4
SLIDES
📊  Session 6 deck                            Week 6
ASSIGNMENTS & SUBMISSIONS
📄  FSA group project report (submitted)      Week 8
```

**Key point:**
```
Surface:      Cash conversion cycle = DIO + DSO − DPO.
Description:  Session 4 notes · Section "Working capital" › para 2
              "Cash conversion cycle = DIO + DSO − DPO"
              [ Open ↗ ]
```

**Interview prep:**
- "prep me for Thursday's interview" → a calendar event Thursday titled "Interview – <Company>" pre-fills the company. Shashank confirms with one tap; the pack builds.
- No such event → `Which company and role?`

---

### PROMPT 5: Actions (email drafts, calendar blocks, Tools tab)

#### ROLE
You are a careful automation engineer. Your rule: the app prepares, the human acts. Nothing leaves the app without an explicit tap, and email is never sent at all.

#### CONTEXT
- Read `CLAUDE.md` and `docs/PROGRESS.md`. PROMPTs 0–4 are complete. This prompt replaces the stubs for `draft_reply`, `schedule` and `open_tool`.
- **Case 4, Task 4:** drafts replies to emails Shashank forwards or describes.
- **Case 4, Task 5:** writes to Google Calendar.
- **Gmail access is read-only** (`gmail.readonly`). The app cannot create Gmail drafts or send email. Drafts live inside the app; Shashank copies them or opens a pre-filled Gmail compose window and sends it himself.
- **Calendar access** is `calendar.events` (read and write events).
- **Tools tab:** one-tap access to the AI tools Shashank built himself.

#### TASK

**Ask me first:**
- Q11: my tools (name, one line about it, link).
- My email sign-off (name and closing line) and default tone (proposed: polite, short, professional).
- Which calendar new events go into (proposed: primary).

**Step A: Draft (`draft_reply`).**
- Three ways in:
  1. **From an email row:** in FIND results or an email's description, a "Draft reply" action.
  2. **Paste:** paste the email into the command box with an instruction, e.g. "reply saying I'll submit Monday".
  3. **Describe:** "reply to Prof saying I'll submit by Monday". The app searches Gmail (via the FIND index) for the most likely thread. It shows that thread as one line and asks "This email?" with Yes / Pick another. It never assumes.
- Output, in a sheet:
  - Subject (editable)
  - Body (editable)
  - Buttons: **Copy** and **Open in Gmail** (a compose window pre-filled with To, Subject and Body; verify the current Gmail compose URL format, and if the body is too long for a URL, fall back to Copy and say so in one line)
- Drafting rules (in the drafting prompt):
  - Use only facts from Shashank's instruction and the email thread.
  - Unknown details become `[placeholders in brackets]`. Never invent dates, numbers, names, promises or attachments.
  - Short: 3–6 sentences unless he asks for more. His sign-off at the end.
- Saved drafts: listed in the Tools tab under "Recent drafts" (one line each: subject + date). Delete with Undo.

**Step B: Schedule (`schedule`).**
- Parse title, date, start and end (IST) in code from the router's `datetime_text`. If the duration is missing, propose 1 hour and show it.
- Show a proposal card:
  - Surface: `<title> · <day> <start>–<end>`
  - Description: calendar name, any overlapping events (read from Calendar: "Overlaps with <event>")
  - Buttons: **Confirm** · Edit · Cancel
- **Only on Confirm**, create the event with `calendar.events`. Store the created event ID.
- After creating: one line, `Added to Calendar · <day> <start>–<end>`, with Undo for 30 seconds. Undo deletes **only the event this action just created**, by its stored ID.
- v1 never edits or deletes any other calendar event.

**Step C: Tools tab (`open_tool`).**
- One row per tool: icon + name. The description holds the one-line purpose and the link.
- One tap opens the tool's link in a new tab (in the installed phone app, in the browser).
- `open_tool` from the command box matches the tool by name or alias. Ambiguous → chips.
- Settings → Tools: add, edit, remove, reorder.
- Under the tools: "Recent drafts" (from Step A).

**Step D: Tests** (fixtures; Google APIs mocked).
- The codebase contains no call to any Gmail send or draft-create endpoint. Add a test that fails if one appears, and a test that the requested Gmail scope is only `gmail.readonly`.
- No calendar write happens without a valid one-time Confirm token tied to that proposal.
- Undo deletes only the stored event ID and nothing else.
- Drafts contain placeholders when facts are missing (fixture: an instruction without a date).
- `open_tool` alias matching and chips.

#### RULES
- Never send email. Never create Gmail drafts through the API. Never request `gmail.compose`, `gmail.send` or `gmail.modify`.
- Never write to Calendar without Confirm. Never edit or delete events the app didn't just create.
- Never invent facts in drafts.
- Every rule in `CLAUDE.md` applies.

#### OUTPUT
- Draft flow, schedule flow, Tools tab, tests, report (including the verified Gmail compose URL format, or UNVERIFIED).

**Done when:**
- [ ] A draft reply appears with Copy and Open in Gmail; nothing is sent.
- [ ] A calendar block is created only after Confirm; Undo removes only that event.
- [ ] My tools open in one tap from the Tools tab and from the command box.
- [ ] All tests pass; committed; `docs/PROGRESS.md` updated.

#### EXAMPLES

**Draft** (illustrative):
- Instruction: "reply to Prof saying I'll submit the case by Monday evening"
- Draft:
  ```
  Subject: Re: Case 4 submission

  Dear Professor [Name],

  Thank you for your email. I will submit the Case 4 write-up by Monday evening.
  Please let me know if you need anything else before then.

  Best regards,
  Shashank
  ```
- Note: `[Name]` stays a placeholder because the professor's name wasn't in the thread or the instruction.

**Schedule:**
- "block Saturday 10 to 12 for FSA revision" → card `FSA revision · Sat 10:00 AM–12:00 PM` → Confirm → `Added to Calendar · Sat 10:00 AM–12:00 PM` (Undo).

---

### PROMPT 6: Go live (cloud backend, phone app, laptop helper)

#### ROLE
You are a DevOps engineer who sets up small, secure, low-cost personal deployments that keep running without babysitting. You compare options with current facts, not memory.

#### CONTEXT
- Read `CLAUDE.md`, `docs/PROGRESS.md` and `docs/SECURITY.md`. PROMPTs 0–5 are complete and working on localhost.
- **Hosting decision (made):**
  - Cloud, locked down: an always-on backend with the scheduler, plus the database in the cloud.
  - The web app is hosted publicly over HTTPS, but only Shashank's Google account can log in.
  - The laptop helper stays on the laptop.
- **Hard requirements:**
  - The backend never sleeps. A host that sleeps when idle would miss the 8:00 AM brief and the T−60 reminders. This rules out any plan that sleeps.
  - The scheduler can run every 5 minutes.
  - HTTPS everywhere (needed for the phone app's install and push notifications).
  - PostgreSQL with pgvector (Neon is the default).
  - Monthly cost within Q13.
- Shashank has used Vercel before; Vercel is the default for `web/`. The Python backend needs an always-on host. Research the options; do not rely on memory for prices or limits.

#### TASK

**Ask me first:**
- Q13: monthly budget.
- Do I want a custom domain, or is the platform's free subdomain fine? (Proposed: free subdomain.)
- Reuse the phone type from Q2 for the install steps. Ask again only if it was never answered or the device has changed.

**Step A: Research and recommend. Wait for my approval before deploying.**
Write `docs/HOSTING.md` with a comparison table built from **current official pricing and docs pages** (link each one):
- For the backend (always-on Python + scheduler): at least 3 options, e.g. Railway, Render, Fly.io, or a small VPS.
- For each option: cost per month; does it sleep when idle; can it run a 5-minute scheduler; region close to India; how much setup effort.
- For the database: Neon (default) plus one alternative. Cover pgvector support, encryption at rest, backups and cost.
- For `web/`: Vercel (default). Note whether `web/` and `api/` should share a domain to keep login cookies simple, and how.
- Recommend one combination. Mark anything you couldn't confirm as UNVERIFIED.

**Step B: Deploy (after approval).**
- Environment variables set in each platform's secret settings, never in code: `DATA_ENCRYPTION_KEY`, Google client ID and secret, VAPID keys, `ALLOWED_EMAIL`, LLM keys, database URL.
- Run Alembic migrations on deploy.
- Update the Google OAuth client with the production redirect URIs and authorised JavaScript origins.
- Health check on `/health`; automatic restart on crash.
- Database backups: confirm the provider's backup or restore feature and its retention; document how to restore.
- CORS and cookies configured for the final domain setup.
- Move the scheduler (sync jobs, reminder job every 5 minutes, brief at 08:00 IST) to the always-on backend. Make sure only one scheduler instance runs (a database lock), so reminders can't double-fire.

**Step C: Laptop helper as a background service.**
- Detect the OS and install `agent/` to start automatically at login:
  - Windows: Task Scheduler or the Startup folder
  - macOS: launchd
  - Linux: a systemd user service
- Point it at the production API with a new device token. Revoke the development token.
- Offline queue: if the laptop is offline, changes are saved locally and sent when it reconnects.

**Step D: Phone.**
- Step-by-step install guide in `docs/PHONE.md`:
  - Android: open in Chrome → Install app
  - iPhone: open in Safari → Share → Add to Home Screen (iOS 16.4+ needed for notifications)
- Enable notifications on the phone, then send a test notification.
- Android: test sharing a WhatsApp message into the app (Share Target).

**Step E: Monitoring that reaches Shashank.**
- If the scheduler hasn't run for 15 minutes, or any source fails 3 syncs in a row, push an alert to all his devices (one line: what's broken and since when).
- Settings → Sources shows the same status.

**Step F: Production checks (with me).**
- Router eval at least 9/10; Find eval 6/6, against production data.
- Add a task due in 65 minutes, close the laptop, and confirm the T−60 push arrives on the phone.
- Next morning: confirm the 8:00 AM brief arrives on the phone with the laptop shut.
- Open a revision pack on the phone in under 1 minute.

**Step G: Security review** (checklist in `docs/SECURITY.md`, each item ticked or explained):
- [ ] Only `ALLOWED_EMAIL` can log in (tested from another Google account).
- [ ] A raw database query shows encrypted text for every field listed in the Data safety model.
- [ ] No secrets in git history (scan with a secret-scanning tool; tell me which).
- [ ] HTTPS only; cookies Secure + HttpOnly + SameSite.
- [ ] The laptop device token can be revoked from Settings.
- [ ] "Delete all my data" works in production (test on a copy or a fresh test account first; ask me before running it on real data).
- [ ] Logs contain no email bodies, document text or tokens (sample check).

#### RULES
- Do not deploy before I approve `docs/HOSTING.md`.
- No plan that sleeps when idle for the backend.
- Never paste secrets into chat, code or logs.
- Never run "Delete all my data" on production data without my explicit OK in that moment.
- Every rule in `CLAUDE.md` applies.

#### OUTPUT
- `docs/HOSTING.md`, `docs/PHONE.md`, an updated `docs/SECURITY.md`, the live app, the laptop helper service, monitoring.
- Report:
  - live URL
  - monthly cost
  - production eval results
  - T−60 and 8:00 AM test results
  - security checklist status

**Done when:**
- [ ] With the laptop shut: the 8:00 AM brief and a T−60 reminder both arrive on the phone.
- [ ] The phone app is installed; Find, Today and Revise work on it.
- [ ] Every security checklist item is ticked or explained.
- [ ] Committed; `docs/PROGRESS.md` updated to "v1 live".

#### EXAMPLES

**Shape of the comparison table in `docs/HOSTING.md`** (fill with current, linked facts; these cells are placeholders, not facts):

| Option | ₹/month | Sleeps when idle? | 5-min scheduler? | Region near India? | Setup effort | Source link |
|---|---|---|---|---|---|---|
| Option 1 | … | … | … | … | … | … |
| Option 2 | … | … | … | … | … | … |
| Option 3 | … | … | … | … | … | … |

**Alert:**
```
Reminder scheduler stopped at 2:10 PM. Reminders may be late.
```

---

## Part D: Appendices (background for Claude Code and for the Case 4 write-up)

### Appendix 1: The nine checks (final)

| # | Check | Answer |
|---|---|---|
| 01 | Problem real? | **Yes.** My work is spread across Nexus, Gmail, Drive, my laptop and chats. Finding a file often takes 15+ minutes, and sometimes I never find it. |
| 02 | Workflow repeated? | **Yes.** Every day: what's due, where's that file. Every term: revision. Before every interview: prep. |
| 03 | Input available? | **Yes.** I give full access to Nexus, Gmail, Drive, Calendar, laptop folders and Granola, plus Google Keep if MESA allows it. |
| 04 | Output valuable? | **Yes.** It gives me a daily 8:00 AM brief, a push 1 hour before every deadline, any file in under 1 minute, and revision and interview packs in under 1 minute. |
| 05 | Impact measurable? | **Yes.** I measure time to find a file, deadlines missed, time to gather revision material, and how often I still search manually. |
| 06 | ROI worth it? | **Yes.** I'll use it every day for the rest of the programme and for job hunting. |
| 07 | Failure risk OK? | **Yes.** It mostly reads and reminds. Email is never sent, calendar changes need Confirm, and "delete" only hides items inside the app. |
| 08 | Judgment protected? | **Yes.** It shows everything; I decide what matters by deleting the rest. |
| 09 | Owner clear? | **Yes.** I own it: I build it, use it and keep it secure. |

### Appendix 2: The five pre-build decisions (final)

**1. Outcome definition**
- Any file, note or answer in **under 1 minute**, with its source one tap away.
- All material for a subject or interview gathered in **under 1 minute**.
- **Zero missed deadlines**: every Nexus deadline gets a push 1 hour before.
- An 8:00 AM IST daily brief with every reminder for the day.
- An outstanding, uncluttered UI on phone and laptop.

**2. Baseline**

| Metric | Today |
|---|---|
| Places I check | 6 apps |
| Time to find one file | Often 15+ minutes |
| Files I can't find at all | Happens regularly (count this week: ___) |
| Time to gather revision material for one subject | Hours, and sometimes incomplete |
| Deadlines missed or nearly missed last month | ___ |

**3. Workflow change**
- Nexus is the single source for deadlines.
- The system shows everything; I delete what doesn't matter. Not deleted = kept. No keep button.
- Every answer carries its source inside the description, one tap to open.
- Everything gets saved into connected Drive or laptop folders so the system can find it.
- The system drafts and I act: I send emails myself, and calendar changes need my Confirm.

**4. Measurement plan** (in the world, not in the logs)
- Monthly: 10 random "where is X?" lookups, all found, each in under 1 minute.
- Monthly: Nexus deadlines met against missed. Target: zero missed.
- Per subject: time to gather Term 1 revision material. Target: under 1 minute.
- Weekly: how often I still search Gmail or Drive manually. Target: almost never.

**5. Kill criterion**
- **Deadlines:** a deadline was on Nexus and I got no reminder. Stop and fix.
- **Answers:** one confident wrong answer, or failing "3 cited answers + 3 clean refusals". Stop and fix retrieval.
- **Router:** it misroutes 2 or more of 10 test messages. Fix before building further.
- **Adoption:** after 4 weeks I still search manually more often than I use the app. Redesign it.

### Appendix 3: What this file deliberately does not decide

These are left open on purpose. Claude Code must ask or verify; it must not guess.
- How Nexus is accessed (PROMPT 3, Step A).
- Which LLM and embedding provider and models (PROMPTs 1 and 2, from Q3).
- Granola access method (depends on Q8).
- Whether Google Keep works on the MESA account (try, then fall back).
- Which backend host, and the exact costs (PROMPT 6, Step A, from current official pages).
- Exact link formats for "Open in Gmail" and Gmail compose (verify before use).
- Case 4 Task 3 wording (Q12).
- What "Business" and "Ilink" mean (Q14). Not in v1 until answered.
- WhatsApp, LinkedIn and social media: no direct connection in v1. Their platforms don't offer a way to read personal messages, and unofficial methods risk account bans. Shashank shares or pastes messages into the app instead (PROMPT 3, Step F).
