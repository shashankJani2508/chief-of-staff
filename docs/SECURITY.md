# Security and data safety

Plain-English summary: the app keeps a copy of your text in a cloud database so search and reminders work with
the laptop shut. That text is locked (encrypted) by the app before it is saved, with a key that lives only in the
server's settings. Someone who stole the database alone would see scrambled text, numbers and dates, not your
emails or notes. Only your Google account can sign in, and "Delete all my data" wipes everything in one step.

## What is stored

Only what the features need: extracted text of documents and emails split into passages (with their exact
location), document titles/paths, AI descriptions, items (deadlines, events, tasks, answers, briefs), drafts,
calendar proposals, reminders and notifications, your recent searches, push-notification subscriptions, encrypted
Google tokens and app settings. Raw files and attachments are never stored; only their extracted text.

## What is encrypted (app-level, before it reaches PostgreSQL)

Columns of type `EncryptedText` / `EncryptedJSON` (`api/models/base.py`) are encrypted in Python with Fernet
(`api/crypto.py`) on write and decrypted on read:

| Table | Encrypted columns |
|---|---|
| `oauth_tokens` | `refresh_token`, `access_token` |
| `sources` | `unreadable` (names of files that failed to parse) |
| `items` | `title`, `payload` (everything the description shows) |
| `push_subscriptions` | `keys` (p256dh + auth) |
| `documents` | `title`, `path`, `ai_description`, `extra` (email from/to/date etc.) |
| `passages` | `location`, `text` (document chunk text, email subjects and bodies) |
| `recent_searches` | `text` |
| `item_events` | `detail` (change history) |
| `briefs` | `content` |
| `notifications` | `title`, `body` |
| `drafts` | `to_addr`, `subject`, `body`, `instruction` |
| `calendar_proposals` | `title` |
| `pack_cache` | `content` |

Nexus/Granola credentials, if ever needed, must use the same encrypted columns.

**Where the key lives.** `DATA_ENCRYPTION_KEY` in the server environment (`.env` locally, the host's secret
settings in production). Never in the database or git. Generate with `.venv\Scripts\python scripts\gen_secrets.py`.
Keep a copy in your password manager: **if every key is lost, the encrypted data cannot be recovered.**

**Key rotation.** `DATA_ENCRYPTION_KEY` may hold several comma-separated keys. The first encrypts new data; all
of them can decrypt (Fernet `MultiFernet`). To rotate: put a new key first, keep the old one after it, re-save the
data (re-encryption job: not yet written), then remove the old key.

## What is NOT encrypted, and the residual risk

Needed in plain form for search, sorting and joins: ids, timestamps (due dates, modified dates, sync times),
`source_type`, `kind`, `meta`, MIME types, content hashes, the tags `doc_type` / `course` / `term` / `project`,
`documents.link` (Drive/Gmail open links), course names in `courses`, tool names/links, `sources.last_error`
(a short, content-free message), and the **embedding vectors**.

Residual risk: embeddings are lists of numbers, not readable text, but they are **not zero-information**; research
shows text can be partly reconstructed or its topic inferred from embeddings. Metadata alone also reveals patterns
(how many documents per course, when deadlines fall, which courses exist). A database leak together with the
server's key exposes everything; protect the host account with 2-factor sign-in.

Decrypted text exists only in the API process while a request is served (and only for the few passages a search
returns); it is never written to disk or logs. Keyword search no longer holds a decrypted corpus in memory.

## Blind search index (keyword search)

Passage text is encrypted, so PostgreSQL cannot index it. `passages.tsv` is a **blind index**: a PostgreSQL
`tsvector` whose "words" are keyed hashes, never real words. For each token of a passage (its text, its document
title and its AI description, lowercase alphanumerics, stopwords skipped) the lexeme is `h` + the first 10 hex
characters of `HMAC-SHA256(search_key, token)`. A search hashes the query words the same way and PostgreSQL's GIN
index finds the passages; BM25 scoring then runs in Python on those few candidates and only the top results are
loaded and decrypted (`api/find/blind.py`, `api/find/fts.py`).

**The key.** `search_key = HKDF-SHA256(first key in DATA_ENCRYPTION_KEY, info="cos-search-v1")`. It is derived on
demand, never stored in the database and never logged. A separate derived key means the index key and the
encryption key are not the same bytes; a database leak alone has neither.

**What the index reveals to someone who has the database but not the key**
- which passages share a word (two passages with the same lexeme contain the same token), and how often a word
  repeats inside a passage (positions);
- how many words each passage has (`ntokens`, the vector size) and how common each hashed word is overall
  (frequency analysis could, in principle, guess very common words such as a person's name if the attacker also
  knows the language and typical content; 40-bit lexemes also collide very rarely);
- the same facts the embeddings already leak (topic similarity). Embeddings stay a separate, accepted residual risk.

**What it does not reveal**: the words themselves, without the key, nor any sentence or order beyond token
positions inside one passage. Titles and descriptions are indexed as hashes too, so they stay as protected as the text.
Someone who has the database **and** the server key can rebuild the hashes, as with everything else
(`docs/SECURITY.md` "residual risk").

**Rotation.** Only the first (encrypting) Fernet key feeds the search key. When it changes, the stored
`settings.search_key_id` (a truncated SHA-256 of the derived key, not the key) no longer matches: every `tsv` is
cleared and the `reindex_search` job rebuilds them (flag `search_index_partial` makes the timer re-run it at once).
Until then searches return results from the passages already re-indexed. Adding a *new* second key at the end of
the list does not change the search key.

## Delete all my data

Settings → "Delete all my data", then type `DELETE` (`api/delete_all.py`):
1. Revokes the Google token at Google (best effort).
2. Wipes every app table (everything except Alembic's `alembic_version`). The allowlist lives in `.env`
   (`ALLOWED_EMAIL`), so it survives.
3. Bumps the session epoch so every existing session cookie stops working, and logs you out.

Nothing outside the app (Gmail, Drive, Calendar, Nexus) is touched.

## Sign-in, sessions and devices

- **Single user.** Google sign-in; only `ALLOWED_EMAIL` is accepted. Any other account gets 403 and nothing is stored.
- **Session cookie** `cos_session`: signed, HttpOnly, SameSite=Lax, Secure when `APP_BASE_URL` is https
  (`api/deps.py`). Logout and "Delete all my data" invalidate all cookies via the session epoch.
- **Laptop helper** uses its own device token. Only its SHA-256 hash is stored (`device_tokens.token_hash`); the
  token is shown once and can be revoked in Settings.
- **Development shortcut** `DEV_LOGIN=true` works only in development and is refused otherwise.

## Logs

Logs carry ids, counts, durations, status codes and exception types only: never email bodies, document text,
titles, queries, tokens or passwords. A second line of defence (`api/logging_setup.py` `RedactFilter`) masks
anything shaped like a bearer token, Fernet token, Google API key or access token.

## AI provider: Google Gemini API

From the Gemini API Additional Terms of Service (https://ai.google.dev/gemini-api/terms, last updated 28 Apr 2026,
checked 24 Oct 2026):
- **Unpaid Services** (free tier, AI Studio): Google uses submitted content and responses to provide, improve and
  develop its products and machine-learning technologies; human reviewers may read and annotate inputs and outputs
  (after disconnecting them from your account); the terms say "Do not submit sensitive, confidential, or personal
  information to the Unpaid Services."
- **Paid Services** (billing enabled on the Cloud project): Google says it does not use prompts or responses to
  improve its products; it logs prompts and responses for a limited period only to detect policy violations, for
  safety/security and legal requirements. No exact retention period is given (UNVERIFIED duration).
- Pricing page (https://ai.google.dev/gemini-api/docs/pricing), row "Used to improve our products": Free Tier
  **Yes**, Paid Tier **No**.

**What the app does about it.** The event keys are shared free-tier keys, so the app runs with
`GEMINI_DATA_POLICY=fixtures_only` (default in `api/config.py`). `api/llm.py` `check_policy()` and
`api/embeddings.py` refuse any call marked `personal=True` (real Gmail/Drive/laptop/Granola/Keep/Nexus/Calendar
text) with `PersonalDataBlocked`. The app then degrades: passages are stored without embeddings (keyword search
still works), AI descriptions are skipped, and AI answers over real documents show "AI answers need a paid-tier
Gemini key. Settings → AI." Only fictional fixture documents and the text you type into the command box go to
Gemini. **Before using real data with AI, replace the event key with your own paid-tier key and set
`GEMINI_DATA_POLICY=all`.** Only the request plus at most 8 retrieved passages are ever sent, never the whole corpus.

## Database host

- **Local development:** embedded PostgreSQL 16 + pgvector via `pgserver` (`DATABASE_URL=embedded`), files on the
  laptop. For development only; not backed up.
- **Production:** Neon (to be confirmed with Shashank in PROMPT 6). From Neon's security overview
  (https://neon.com/docs/security/security-overview, checked 24 Oct 2026): data at rest is encrypted with AES-256;
  TLS is required for all connections (use `sslmode=verify-full`); backups are kept in cloud object storage with
  versioning, retained for 30 days and encrypted server-side. Point-in-time restore window and procedure:
  UNVERIFIED (not on that page; check https://neon.com/docs and the plan's history-retention limit in PROMPT 6).
  App-level encryption still applies, so Neon only ever holds ciphertext for the columns above.

## Security checklist (PROMPT 6 Step G)

Status as of 24 Oct 2026 (prototype on localhost; nothing deployed). Unchecked items stay unchecked until tested.

- [ ] Only `ALLOWED_EMAIL` can log in (tested from another Google account). Automated test exists; live test pending Google setup.
- [ ] A raw database query shows encrypted text for every field listed in the Data safety model. Automated test exists for local DB; production check pending.
- [ ] No secrets in git history (scan with a secret-scanning tool; name the tool).
- [ ] HTTPS only; cookies Secure + HttpOnly + SameSite. HttpOnly + SameSite in code; Secure needs the HTTPS deployment.
- [ ] The laptop device token can be revoked from Settings.
- [ ] "Delete all my data" works in production (test on a copy first; ask Shashank before running on real data).
- [ ] Logs contain no email bodies, document text or tokens (sample check).
- [ ] Paid-tier Gemini key in place before `GEMINI_DATA_POLICY=all`.
