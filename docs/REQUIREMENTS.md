# Requirements

Sources: `CLAUDE.md` (the brief), `docs/BUILD_PROMPTS.md` Part A ("Decisions already made", "V2: implementation
contract"), `docs/ARCHITECTURE.md` ("Decisions recorded", 24 Oct 2026) and the Components Map
(`docs/components-map.webp`, the architecture source of truth).

## Confirmed requirements

**Who and where**
- One user: Shashank Jani. Only the email in `.env` `ALLOWED_EMAIL` can sign in; everyone else gets 403.
- One interface: an installable web app (PWA) on laptop (browser) and phone (OPPO Reno 12 5G, Android, Chrome).
- All times stored in UTC, displayed in IST (Asia/Kolkata). Dates typed by Shashank are parsed in code, never by the AI.

**The three problems**
1. FIND: any file, note or answer in under 1 minute, with its source (document, exact location, verbatim quote, open link).
   If the documents do not contain the answer, the reply is exactly `Not found in the documents provided.`
2. REMIND: every Nexus deadline (Nexus is the only source of programme deadlines, plus tasks he adds in the app),
   an 8:00 AM IST daily brief (Monday adds "Week ahead"), and a push notification 60 minutes before each deadline.
3. REVISE & PREP: every document for a subject, a term or an interview gathered into a pack in under 1 minute.

**Product rules**
- Tabs: Today · Find · Revise · Tools. Settings opens from an icon. Same command box on every tab; a router decides intent.
- One line per item (icon + short title + at most one meta). Everything else is in a description, closed by default.
- Show everything; there is no Keep button. Delete = hide inside the app only, Undo for 5 seconds, restore in
  Settings → Deleted items. Deleted items never come back on the next sync.
- Email: drafts inside the app only, never sent. Calendar: an event is created only after he taps Confirm.
- Every source is a separate adapter with its own feature flag, sync cursor, health status, bounded retries and
  error display in Settings. One failing source never stops the others.
- Sensitive text is encrypted by the app before it reaches the database (see `docs/SECURITY.md`).

**Google access (one consent screen)**: `openid`, `userinfo.email`, `userinfo.profile`, `gmail.readonly`,
`drive.readonly`, `calendar.events`. Keep (`keep.readonly`) only if Q9 is yes and MESA's admin allows it.

**Decisions recorded (24 Oct 2026)**

| Topic | Decision |
|---|---|
| Phone (Q2) | Android, OPPO Reno 12 5G; install via Chrome; Web Share Target enabled |
| AI provider (Q3) | Google Gemini API: `gemini-3.5-flash-lite` (fast), `gemini-3.5-flash` (smart), embeddings `gemini-embedding-2` at 768 dims |
| AI data policy | Event keys are free tier, so `GEMINI_DATA_POLICY=fixtures_only`: real personal text is never sent to Gemini until a paid key is set |
| Internal OAuth app (Q4) | Unknown; `docs/GOOGLE_SETUP.md` covers both Internal and External |
| Local database | Docker not installed; embedded PostgreSQL 16 + pgvector via `pgserver` (`DATABASE_URL=embedded`) |
| Production database | Neon (confirm with Shashank before creating anything) |
| Telegram | Not in v1 (see discrepancy below) |

## Explicit non-goals (v1)

- No Telegram bot or any second interface.
- No sending email, and no Gmail drafts API (`gmail.compose`, `gmail.send`, `gmail.modify` are never requested).
- No deleting, editing, archiving or marking-as-read anything in Nexus, Gmail, Drive, Calendar, Granola or Keep.
  The only external write is a Calendar event after Confirm (and deleting that same event on Undo).
- No WhatsApp or LinkedIn connections (text can be shared into the app on Android; nothing is read from those apps).
- No web research by default. If it is ever enabled it is opt-in and kept in a separate group, never mixed with
  evidence from his own documents.
- No storing raw attachment or laptop files; only extracted text.

## Unresolved questions

| # | Question | Needed in | Effect until answered |
|---|---|---|---|
| Q1 | Nexus web address, how he logs in, calendar export or email notifications? | PROMPT 3 | Nexus adapter stays disabled behind its flag; fixtures only |
| Q5 | Drive scope: whole Drive or specific folders? Include "Shared with me"? | PROMPT 2 | Drive sync off |
| Q6 | Laptop folders to index (full paths) | PROMPT 2 | Laptop helper indexes nothing |
| Q7 | Gmail: index from which date? | PROMPT 2 | Gmail sync off |
| Q8 | Granola plan (Basic, Business, Enterprise) | PROMPT 2 | **Answered 29 Oct 2026: free plan.** Personal API keys are not available on it (docs.granola.ai: Business or Enterprise needed), so the Granola adapter stays off. Options if wanted later: a Business/Enterprise seat (then add the `grn_` key), or export notes to a laptop folder for the laptop helper. No unofficial methods. |
| Q9 | Google Keep needed (and allowed by MESA's admin)? | PROMPT 2 | Keep scope not requested |
| Q10 | 6 real FIND test questions (3 answerable with file + location, 3 unanswerable) | PROMPT 2 | FIND eval runs on fixture questions only |
| Q11 | AI tools for the Tools tab (name + link) | PROMPT 5 | Two labelled fixture tools in development |
| Q12 | Case 4 Task 3 exact wording | PROMPT 1 | Task 3 is UNKNOWN; nothing is built for it |
| Q13 | Hosting budget per month | PROMPT 6 | No deployment |
| Q14 | What are "Business" and "Ilink" from the original list? | Later | Not built |

## Components Map → Case 4 tasks

| Case 4 task | Components Map path | Router intent / feature |
|---|---|---|
| Task 1 | Router → FIND → hybrid search (BM25 + vectors, RRF) → evidence-gated answer | `find_file`, `ask_docs` |
| Task 2 | Router → REMIND → Nexus deadlines + in-app tasks | `whats_due` (Today tab) |
| Task 3 | UNKNOWN: wording not supplied (Q12). Not mapped, not guessed | none |
| Task 4 | Router → ACTIONS → draft in app (never sent) | `draft_reply` |
| Task 5 | Router → ACTIONS → calendar proposal → human Confirm → `events.insert` | `schedule` |
| Task 6 | Scheduler → REMIND → 08:00 IST brief; Monday adds "Week ahead" digest | brief / Monday digest |

## Discrepancy: PWA versus Telegram (for the assessment write-up)

The Case 4 brief screenshot asks for "one Telegram interface". This build deliberately uses one installable web
app (PWA) instead, following the Components Map and Shashank's recorded decision ("Telegram: Not used. The app
is the only interface."). Reasons: the one-line rows with tap-open source descriptions, swipe-to-delete with Undo,
the Confirm step for calendar writes and the Revise packs need a real screen; push notifications and the 8:00 AM
brief work through Web Push; and it avoids a second interface holding personal text on a third-party chat
service. The requirement it serves (one place to ask, find and be reminded) is met by the single command box on
every tab. Telegram is not built and would be a separately approved scope change.
