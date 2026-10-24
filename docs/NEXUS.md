# Nexus access: investigation plan (PROMPT 3, Step A)

**Status: awaiting Q1 answers and approval — nothing built that touches Nexus.**

Nexus is MESA's course portal and the single source of truth for deadlines. Nothing about Nexus
(its URL, login, pages or data format) is assumed anywhere in the code. `SOURCE_NEXUS_ENABLED`
stays `false` and `NexusAdapter.fetch_deadlines()` raises `SourceDisabled` until you approve a method.

What is already built and tested (it does not depend on how Nexus is read): the deadline sync core in
`api/sources/nexus.py` (`apply_deadline_snapshot`). Given the full current list of deadlines it:
upserts by id, records due-date moves (history + changed dot + new reminder + "Deadline moved" push),
keeps removed deadlines with "Removed on Nexus on <date>" (reminder cancelled, push once), and pushes
"Nexus sync failing since <time>. Deadlines may be out of date." after 3 failed syncs in a row.

## Q1: questions for Shashank

1. What is the Nexus web address you use?
2. How do you log in (MESA Google account / SSO, or a separate Nexus username and password)? Is there 2-step verification?
3. Does Nexus offer a calendar export ("Subscribe", "Export calendar", an iCal/ICS link)?
4. Does Nexus email you when a deadline is added or changed? (Cross-check only, never the source.)
5. Does MESA allow automated, read-only access to Nexus for your own account? Please confirm in writing (or ask IT).
6. For a deadline that has a date but no time, when should the reminder fire? Proposed default: treat it as due 11:59 PM IST and remind at 10:59 PM (UNVERIFIED: waiting for your answer).

## Options, in order of preference

Checklist for the investigation (read-only, done with you, nothing automated until approved):

- [ ] **1. Official API or developer documentation.** Look for "API", "developers", "integrations" in Nexus help pages or ask MESA IT.
  - Needs: an API key or OAuth app from MESA, stored encrypted (`.env` key + app-level encryption).
  - Polite poll: every 15 minutes (the job interval), backoff on errors.
  - Stability: best. Breaks only on an announced API version change.
- [ ] **2. Calendar export (ICS / "subscribe to calendar" link).**
  - Needs: the private feed URL (treated as a secret: encrypted at rest, never logged).
  - Polite poll: every 15 minutes; ICS feeds are often cached server-side, so changes may lag (UNVERIFIED for Nexus).
  - Stability: good. Breaks if the feed URL is rotated; ICS may lack the Nexus link or description.
- [ ] **3. Pages after login (structured JSON the page itself requests, or HTML only).** Inspect with browser developer tools (Network tab) while you are logged in, together with you.
  - Needs: a logged-in session. If a browser login (e.g. Playwright) is required: session cookie stored encrypted, re-login only when the session expires (at most once a day), and on login failure the sync is marked failed (the 3-failure alert fires) — never retried in a tight loop. If login needs 2-step verification, automated login is not possible without your tap each time.
  - Polite poll: every 15 minutes with exponential backoff; one request per page.
  - Stability: JSON is moderate; HTML scraping is fragile (any layout change breaks parsing; the failure alert catches it).
- [ ] **4. Notification emails (Gmail).** Cross-check only, never the source of deadlines.
  - Needs: nothing new (Gmail read-only is already in scope).
  - Use: warn if an email mentions a deadline that the Nexus sync does not have.

## Recommendation

Prefer option 1, else 2, else 3 (JSON before HTML). The recommendation becomes final only after the
Q1 answers and your approval, and after MESA confirms automated access is allowed.

## Deadline identity

Use the Nexus id when Nexus exposes one. Otherwise a stable hash of course + title + created date
(`stable_deadline_id`). With the hash, an edited title looks like "removed + new", so an id is preferred.
