# Chief of Staff: Case 4 submission summary

**Problem.** An MBA student in a 12-month programme has information spread across Nexus (the course portal), Gmail,
Google Drive, Google Calendar, laptop folders and meeting notes. He loses time finding things, misses deadlines and
cannot quickly gather material for revision or interviews.

**What the prototype does.** One private, installable web app (phone and laptop) with four tabs, Today · Find ·
Revise · Tools, and one command box on every tab. It finds any file or answer with its exact source, shows every
deadline with an 8:00 AM IST brief and a push 60 minutes before each deadline, and builds a revision or interview
pack in under a minute. It reads only; it never sends email or changes anything at the source.

## Architecture (mapped to the Components Map)
- **Source connectors**: one isolated adapter per source (Gmail, Drive, Calendar, Nexus, Granola, Keep), each with a feature flag, sync cursor, health status and bounded retries; one failure never stops the others.
- **Laptop helper** (`agent/`): indexes only chosen folders, sends extracted text (never raw files) over HTTPS with a revocable device token.
- **Indexer + search**: passages with exact locations; hybrid search = BM25 (`rank_bm25`) + pgvector similarity, merged with Reciprocal Rank Fusion; one AI description per changed file.
- **Router**: the command box classifies intent (find_file, ask_docs, whats_due, capture_task, revise, interview_prep, draft_reply, schedule, brief, open_tool); dates are parsed in code in IST, never by the AI.
- **FIND / REMIND / REVISE & PREP / ACTIONS** handlers, plus an in-process **scheduler** (reminders every 5 min, brief at 08:00 IST) with database locks so nothing fires twice.
- **Encrypted storage + human confirmation**: PostgreSQL with app-level encryption; calendar writes only after Confirm; drafts never sent.

## How the three problems are solved
1. **FIND**: type a question or file name; ranked one-line results open to show source, location, quote and link. AI answers are shown only if code verifies every citation and exact quote; otherwise the reply is exactly "Not found in the documents provided."
2. **REMIND**: Today shows overdue, today and coming-up items from Nexus and in-app tasks; a push fires at T−60; the 08:00 brief adds "Week ahead" on Mondays.
3. **REVISE & PREP**: course/term packs and interview packs group every relevant document in a stable order with links and locations.

## Safety rules enforced in code
- Only the allowlisted Google account can sign in (others get 403, nothing stored).
- Narrow Google scopes on one consent screen: Gmail and Drive read-only, Calendar events only.
- Sensitive text encrypted before it reaches the database; key only in server secrets; one-click "Delete all my data".
- Delete = hide in the app only, with 5-second Undo and restore; nothing external is ever deleted.
- Evidence gate: citation IDs and verbatim quotes are checked by code before an answer is shown.
- AI privacy gate: with the free-tier key, real personal text is never sent to Gemini (`GEMINI_DATA_POLICY=fixtures_only`).
- Logs hold ids, counts and error types only, with a redaction filter for tokens and keys.

## Pending, and why
- **Nexus**: access method needs Nexus details and MESA's approval (Q1); adapter disabled until verified.
- **Google Cloud setup**: needs Shashank to create the OAuth client (`docs/GOOGLE_SETUP.md`); Internal vs External unknown (Q4).
- **Paid Gemini key**: event keys are free tier, where Google may use data to improve products, so AI on real data waits for his own paid key.
- **Real FIND test questions (Q10)** and Case 4 Task 3 wording (Q12, not guessed); cloud hosting (PROMPT 6, Q13).
- Telegram: the brief's screenshot mentions it; v1 deliberately uses the PWA only (see `docs/REQUIREMENTS.md`).

## How to run the demo
1. First time: `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1`.
2. Then double-click `scripts\dev.cmd` and open http://localhost:3000.
3. In development, sign in with the dev login and explore the clearly labelled fixture data: Today (deadlines, events, task), Find (ask a question about the fixture documents), Revise (a course pack), Tools.
Details: `README.md`; progress and test results: `docs/PROGRESS.md`.
