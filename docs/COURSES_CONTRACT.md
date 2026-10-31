# Courses tab: contract between backend (api/) and web (web/)

Goal (Shashank, 31 Oct 2026): a **Courses** tab that mirrors Nexus: Term chips (Pre-Term · Term 1 · Term 2) →
course cards (course title + professor) → a course page with **Lectures** and **Materials**. Each lecture shows its
Nexus session notes, its recording, the materials published for it, and its **Circleback summary**. Circleback
joins lectures from the calendar by itself and sends the notes to the app by webhook, so nothing is manual.

All times: store UTC, send ISO-8601 UTC strings, plus a ready-made IST `label` for display.

## Data sources (read-only)
- Nexus MCP (api/sources/nexus_mcp.py, already built): `list_courses` (title, term, instructor,
  instructorLinkedIn, type, startDate, endDate), `get_schedule` (events: id, title, type, status, cancelled,
  start, end, course, term, instructor, room, meetingLink, attendanceRequired, notes, attachments; max 62 days
  per call), `get_course_content` (already indexed as documents, source "nexus", tags course+term).
- Circleback webhook (official, https://circleback.ai/docs/webhook-integration): POST JSON with `id`, `name`,
  `createdAt`, `duration` (seconds), `url`, `recordingUrl`, `tags`, `icalUid`, `attendees[{name,email}]`, `notes`
  (Markdown), `actionItems[{id,title,description,assignee{name,email},status PENDING|DONE}]`,
  `transcript[{speaker,text,timestamp}]`, `insights`. Header `X-Signature` = hex HMAC-SHA256 of the RAW body with the
  signing secret. Retries up to 9 times, so dedupe on `id`. Link to a meeting: `https://circleback.ai/meetings/<id>`.

## Matching a Circleback meeting to a lecture (backend, in code, never the LLM)
1. Time overlap: the meeting's start (`createdAt`) falls within [event.start − 30 min, event.end + 30 min] of a
   scheduled class event of some course. Strongest signal.
2. If several courses overlap, pick by fuzzy match (rapidfuzz) of the meeting `name` against course title +
   instructor name; require a clear winner.
3. If no event overlaps, fall back to the meeting `name` matching exactly one course title/instructor with high
   confidence AND the same IST day as one of that course's events.
4. Otherwise leave it **unsorted** (still searchable in Find). Never guess.

## Backend endpoints (all require the signed-in user except the webhook)
`GET /api/courses` →
```json
{ "terms": [ { "term": "Term 2", "courses": [CourseCard] } ], "unsorted": { "count": 0 } }
```
Terms ordered Pre-Term, Term 1, Term 2 …; courses by title.

`CourseCard`:
```json
{ "id": 12, "name": "AI with Mihirr Sose", "instructor": "Mihirr Sose", "instructor_linkedin": "https://…",
  "kind": "core", "term": "Term 2", "starts_on": "2026-10-21", "ends_on": "2026-12-01",
  "lectures": 14, "upcoming": 9, "materials": 23, "summaries": 3,
  "next_lecture": { "starts_at": "2026-11-02T04:30:00Z", "label": "Mon 2 Nov · 10:00 AM" } }
```
`kind` is "core" or "other" (Nexus type: core vs Soft Skills / Business Acumen / elective).

`GET /api/courses/{course_id}` →
```json
{ "course": CourseCard, "lectures": [Lecture], "materials": [Section] }
```
`lectures` chronological (oldest first) with `number` 1..n (cancelled ones are listed but not numbered).
`materials` = `Section[]` (existing schema in api/schemas.py) of every Nexus document of the course, grouped
in this fixed order, empty groups omitted: "Pre-reads", "Outlines & notes", "Slides", "Resources", "Class
recordings", "Other". Items are the existing `ItemOut` (api.find.index.document_to_item).

`Lecture`:
```json
{ "id": 77, "number": 3, "title": "AI with Mihirr Sose", "starts_at": "2026-10-28T04:30:00Z",
  "ends_at": "2026-10-28T06:00:00Z", "label": "Wed 28 Oct · 10:00–11:30 AM",
  "status": "past", "room": "Room 4", "meeting_link": null, "attendance_required": true,
  "notes": "Session notes text from Nexus or null",
  "attachments": [ { "title": "Slides.pdf", "url": "https://…" } ],
  "recording": { "title": "Session 3", "url": "https://youtube.com/…" },
  "materials": [ItemOut],
  "summary": Summary }
```
`status`: "upcoming" | "past" | "cancelled". `recording`, `notes`, `room`, `meeting_link`, `summary` may be null.
`materials` (per lecture): Nexus documents of the course published on or after this lecture's IST day and before
the next lecture's day (and documents whose file name contains `-L<number>`); materials published before the
first lecture are attached to lecture 1. Class recordings are matched by their IST date instead.

`Summary` (a Circleback meeting stored as a document, source "circleback"):
```json
{ "document_id": 981, "title": "AI with Mihirr Sose", "at": "2026-10-28T04:31:00Z", "label": "Wed 28 Oct · 10:01 AM",
  "duration_min": 88, "notes_md": "## Summary\n…", "action_items": [ { "title": "…", "description": "…",
  "assignee": "Shashank Jani", "status": "PENDING" } ], "attendees": [ { "name": "…", "email": "…" } ],
  "url": "https://circleback.ai/meetings/123", "dismiss_url": "/api/documents/981/dismiss" }
```
`GET /api/courses/unsorted` → `{ "summaries": [Summary], "picker": [ { "course_id": 12, "name": "…", "term": "Term 2",
"lectures": [ { "id": 77, "label": "Wed 28 Oct · 10:00 AM", "number": 3 } ] } ] }`.
`POST /api/courses/lectures/{lecture_id}/summary` body `{ "document_id": 981 }` → the updated `Lecture`
(attaches a Circleback meeting to that lecture, sets its course/term tags locked). Idempotent.

## Webhook (public, no session)
`POST /api/hooks/circleback`: verify `X-Signature` over the raw body with `CIRCLEBACK_WEBHOOK_SECRET`
(constant-time compare). Secret unset → 503; bad or missing signature → 401 (store nothing). Valid → upsert by
meeting `id` (idempotent), index notes + action items + transcript as passages (exact locations like
`Circleback "<name>" › Notes` / `› Action items` / `› Transcript 00:12:30`), run the matching above, reply 200
with `{ "ok": true, "matched": true|false }` quickly. Body limit per Vercel is 4.5 MB: reject larger with 413.
Log ids and counts only, never notes or transcript text.

## Web
New primary tab **Courses** between Today and Find. Routes `/courses` and `/courses/[id]`.
- `/courses`: Term chips (default: the term with the next lecture, else the latest), grid of course cards
  (course title, professor name, small chips: lectures · materials · summaries, "Next: Mon 2 Nov · 10:00 AM"),
  an "Unsorted lectures (n)" row when `unsorted.count > 0`.
- `/courses/[id]`: header (title, professor with LinkedIn link, term, dates) and a segmented control
  **Lectures · Materials**. Lectures: one-line rows (icon + "Lecture 3 · Wed 28 Oct" + one meta such as
  "Summary" or "Upcoming"); the description holds: Nexus session notes, recording link, attachments, the
  lecture's materials (links), and the Circleback summary (Markdown rendered safely, never raw HTML), its action
  items, attendees and an "Open in Circleback" link. Materials: the `Section[]` groups with the shared ItemList.
- `/courses/unsorted`: unsorted summaries, each with a "Move to lecture" picker (calls the POST above).
- The one-line row rule, command box, v2 design tokens, delete + Undo, dark/light, 44px targets, no horizontal
  overflow at 320–1920 all still apply. Empty states: "No lectures yet." / "No materials yet."

---

# CHANGE 2 (31 Oct 2026, from Shashank): ONE "Lecture" view + faithful handwritten notes

This replaces the "Lectures · Materials" segmented control and the per-course `materials` section above.

## Course page = a single **Lecture** view
`/courses/[id]` has no tab bar. It lists the lectures (one-line rows as before). Opening a lecture shows, in this
fixed order, only the groups that have content: **Pre-reads**, **Slides** (decks/PPTs), **Post-reads**, **Resources**,
**Recording** (link) and **Lecture summary** (Circleback), then **My notes** (handwritten uploads) with an
"Upload handwritten notes" button. Material that belongs to no lecture (course outline, general resources, quiz
codes) shows in a "Course-wide" group under the lectures. No separate Materials tab.

Backend grouping rule (code, not LLM): classify each Nexus document by its Nexus **topic title** first
(`Document.extra["topic"]`: "Pre-Reads" -> Pre-reads, "Post Reads" -> Post-reads, "Decks" -> Slides,
"Resources"/"<Name>'s Resources" -> Resources, "Class Recordings" -> Recording, "Outlines" -> Course-wide), then by file
type (pptx/ppt/key -> Slides), then by title (/post[- ]?read/i, /pre[- ]?read/i), else Resources.

## Contract changes
`GET /api/courses/{id}` -> `{ "course": CourseCard, "lectures": [Lecture], "course_wide": [Section] }` (no `materials`).
`Lecture.materials` is replaced by `Lecture.groups: [Section]` (existing `Section`/`ItemOut` schemas, group titles exactly
"Pre-reads" | "Slides" | "Post-reads" | "Resources" | "Other"; the recording stays in `Lecture.recording`, the summary in
`Lecture.summary`), and `Lecture.my_notes: [HandNote]` (newest first). `CourseCard.materials` stays a number.

`HandNote`:
```json
{ "id": 1203, "lecture_id": 77, "label": "Notes · Wed 28 Oct", "created_at": "2026-10-28T09:12:00Z",
  "image_url": "/api/courses/notes/1203/image", "blocks": [Block], "edited": false,
  "ai": { "model": "gemini-3.5-flash", "free_tier": true }, "dismiss_url": "/api/documents/1203/dismiss" }
```
`Block` (discriminated on `type`; a faithful TRANSCRIPTION of the page, never new content; any word the model cannot
read is written `[?]`; `uncertain: true` marks blocks containing one):
- `{"type":"text","text":"...","style":"normal|heading|underlined|struck","uncertain":false}`
- `{"type":"bullet","level":0,"text":"...","uncertain":false}`  (level 0..4; also used for numbered points, keep the written number in `text`)
- `{"type":"checkbox","checked":true,"level":0,"text":"...","uncertain":false}`  (a drawn box / tick box; checked = ticked)
- `{"type":"box","children":[Block]}`  (text drawn inside a box or callout)
- `{"type":"table","rows":[["a","b"],["c","d"]]}`
- `{"type":"tree","root":{"text":"...","children":[Node]}}`  (a mind map or hierarchy; Node = {"text","children"})
- `{"type":"diagram","nodes":[{"id":"n1","text":"...","boxed":true}],"edges":[{"from":"n1","to":"n2","label":null}]}`  (flows/arrows that are not a tree)
- `{"type":"drawing","note":"[drawing: short neutral description]"}`  (a sketch that is not text; describe, never interpret)
Order = reading order of the page. No summarising, no corrections, no added headings or explanations.

Endpoints (user auth):
- `POST /api/courses/lectures/{lecture_id}/notes` body `{ "image_b64": "<base64 jpeg/png/webp>", "mime": "image/jpeg",
  "ai_consent": true, "label": null }` -> `HandNote`. The web client downsizes the photo to <= 2000 px JPEG first (Vercel body
  limit 4.5 MB; reject bigger with 413). Free-tier Gemini keys may be used by Google to improve its products, so while
  `GEMINI_DATA_POLICY=fixtures_only` the server refuses with HTTP 409 `{ "detail": "consent_required" }` unless
  `ai_consent` is true (a per-upload, explicit tick in the UI). With a paid key (`GEMINI_DATA_POLICY=all`) consent is not required.
  Stores the original image encrypted, calls the vision model, stores the transcription as a Document (source "notes",
  doc_type "personal_note", tags course+term locked, `extra.session_id`) with passages so Find and Revise ("My notes") can use it.
- `GET /api/courses/notes/{note_id}/image` -> the original image bytes (auth required, `Cache-Control: private, no-store`).
- `PATCH /api/courses/notes/{note_id}` body `{ "blocks": [Block] }` -> `HandNote` (the user's corrections win; `edited: true`; re-index).
- Delete = the existing document dismiss/restore endpoints (hides in the app only, with Undo).

## Web additions
Upload flow in each lecture's "My notes": pick a photo (camera on phone via `<input type="file" accept="image/*" capture>` plus gallery),
downscale on a canvas, show a one-time clear notice and a required checkbox "Send this photo to Google's Gemini (free tier) to be
transcribed" while the API says consent is required (409), progress state, then the result. The note view shows the ORIGINAL IMAGE
beside (desktop) or above (phone) the transcription so he can check it; an "Edit" mode lets him fix words (changes `blocks`, PATCH);
`uncertain` blocks get a subtle marker. Renderers: checkbox -> a real checkbox glyph (checked/unchecked, read-only), box -> a bordered
container, tree -> an indented tree with connector lines, diagram -> a small SVG (nodes as rounded rects, boxed nodes with a border, arrows),
table -> a table, drawing -> an italic placeholder line. Plain-text only: never render model output as HTML.
