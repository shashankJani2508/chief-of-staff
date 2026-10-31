# UI/UX spec: Chief of Staff web app

This describes what is implemented in `web/` (tokens in `web/src/app/globals.css`, fonts in
`web/src/app/layout.tsx`). If the code and this file disagree, the code wins and this file is a bug.

## 1. Direction (the visual-system proposal)

| Area | Decision | Why |
|---|---|---|
| Personality | Quiet, editorial, personal. A notebook, not a dashboard. | He opens it many times a day; it must calm, not compete. |
| Colour | Cream paper (light) and warm ink (dark), ink text, one brick accent. | Translates the reference's cream-on-brick identity; one accent keeps "what can I press" obvious. |
| Typography | STIX Two Text (serif) for page titles, wordmark and verbatim quotes; Geist for all UI text; Geist Mono only for tokens/code. | STIX is the reference's verified text face; a serif marks "headline" and "quoted evidence", sans keeps dense rows readable. |
| Layout | One centred column (max 760px). Sidebar 232px at ≥768px; bottom tab bar below. | Reading width stays comfortable on 1440–1920 screens; one-handed use on phones. |
| Surfaces | Hairlines first. Today and Find are plain lists; panels (raised, 14px radius, faint shadow) only for groups that are a unit: command results, Settings groups, course tiles. | "No big card per section"; panels where grouping carries meaning. |
| Command box | The one raised, 52px control at the top of every tab, with a submit circle and Ctrl/⌘ K hint. | It is the main way in; it should be found without reading. |
| Rows | Source-tinted icon tile + title + one meta. Meta is smaller and muted; overdue meta is warning-coloured, due within 3 h is accent. | Title first, time second; colour carries source and urgency but text always says it too. |
| Descriptions | Closed by default; open with a spring-like height change; label/value grid, serif quotes with a brick rule, pill link buttons, history timeline. | Progressive disclosure: evidence is one tap away, never on the surface. |
| Motion | 120 ms controls, 200 ms fades, 320 ms structure (descriptions, toasts). All zeroed under reduced motion. | Motion only explains a change of state. |
| Accessibility | AA contrast in both themes, 44px targets, visible 2px focus ring, keyboard for everything. | Single user, but on many devices and in many lighting conditions. |

Not used, on purpose: greetings, gradients (except the skeleton shimmer), glass/blur, orbs,
illustrations, emoji, stat cards, decorative badges.

## 2. Tokens

Colour roles (light / dark):

| Token | Light | Dark | Use |
|---|---|---|---|
| `--surface` | #faf7f1 | #131110 | page |
| `--surface-raised` | #fffdf9 | #1b1817 | command box, panels, popovers |
| `--surface-sunken` | #f1ece3 | #221e1c | pressed, skeleton, tags |
| `--surface-hover` | #f5f0e8 | #201c1a | row hover |
| `--nav-surface` | #f4efe6 | #171413 | sidebar, tab bar |
| `--text` / `--text-muted` / `--text-faint` | #1d1a16 / #675f54 / #958c7f | #f2ede4 / #aaa196 / #7f776d | body / meta & labels / decorative separators only |
| `--border` / `--border-strong` | #e7e0d4 / #d5ccbd | #2c2724 / #3d3632 | hairlines / controls |
| `--accent` (+`-soft`, `-contrast`) | #a3402c | #ee8a72 | active nav, focus, primary button, links, "due soon" |
| `--warning` (+`-soft`) | #8a5300 | #e5ac52 | overdue |
| `--danger` (+`-soft`) | #b3261e | #ff8b80 | delete, errors |
| `--success`, `--info` | #2f6b3a, #2d5b8a | #86c98f, #8ab4e8 | synced, syncing |
| `--ink` / `--ink-contrast` | text / surface | text / surface | toast |
| `--src-*` | drive, gmail, calendar, nexus, laptop, granola, keep, fixture | lighter equivalents | icon tiles and dots only |

Other tokens: spacing 4px grid (`--space-1..8`); radii 8 / 10 / 14px; `--shadow-1` (hairline lift),
`--shadow-2` (floating layers), `--shadow-focus` (3px accent halo on fields); z-index
`--z-sticky 20`, `--z-popover 30`, `--z-nav 40`, `--z-toast 50`; motion `--dur-fast 120ms`,
`--dur-base 200ms`, `--dur-spring 320ms`, `--ease`, `--ease-spring`; layout `--row-min 48px`,
`--tabbar-h 60px`, `--sidebar-w 232px`, `--content-w 760px`.

Tailwind names: `bg-surface`, `bg-raised`, `bg-sunken`, `bg-hover`, `bg-nav`, `text-text`,
`text-muted`, `text-faint`, `border-line`, `border-line-strong`, `text-accent`, `bg-accent-soft`,
`text-warning`, `text-danger`, `text-success`, `bg-ink`, `font-display`, `font-mono`.

## 3. Typography

| Style | Face | Size / line | Notes |
|---|---|---|---|
| Page title (h1) | STIX Two Text 400 | 32px (38px ≥768) / 1.1 | `PageHeader` |
| Section heading (h2) | Geist 600, uppercase, 0.09em | 12px | with a count pill |
| Item title | Geist 400 (500 when open) | 15px | truncates |
| Command input | Geist | 16px | 16px avoids iOS zoom |
| Description text | Geist | 14px; labels 12.5px muted | |
| Quote | STIX Two Text italic | 17px / snug | brick left rule |
| Metadata | Geist, tabular figures | 13px | never truncated |
| Buttons / nav | Geist 500 | 14px / 11px tab labels | |

Fonts are self-hosted by `next/font` at build time; the browser never calls a font CDN.

## 4. Layout and navigation

- **≥768px:** sticky left sidebar (232px, `bg-nav`, hairline right edge): brand (monogram + serif
  wordmark), Today/Find/Revise/Tools, Settings separated at the bottom. Active item: soft brick
  fill, brick icon, 3px brick bar at the left edge, `aria-current="page"`.
- **<768px:** top bar (brand, Settings icon 44px) and a fixed bottom tab bar (60px + safe area) with
  a soft pill behind the active icon. Page content gets bottom padding so nothing hides under it.
- **Content:** one column, max 760px, centred in the space right of the sidebar; 16px gutters on
  phones, 40px on laptops. The command box is sticky at the top on phones.
- **Breakpoints used:** 360px (description indent), 420/440px (form and description grids),
  640px `sm` (Today context line on one row), 768px `md` (sidebar), 1024px `lg` (3 course tiles).

## 5. Components (in `web/src/components`)

| Component | Notes |
|---|---|
| `AppShell` | auth guard, sidebar / tab bar, skip link, offline line, toast provider |
| `Brand` | `Monogram` (brick tile, serif C) and `Wordmark` |
| `CommandBox` | the one command box; Ctrl/⌘ K and `/` focus it; Esc clears or closes; ignores empty input and duplicate submits; suggestion chips + (Find) recent searches while focused and empty; results in a panel with a header bar for item lists and calendar previews; `runCommand()` lets empty states submit a chip |
| `ResultView` | router result types; refusal renders exactly `Not found in the documents provided.`; chips max 3; `PackView` with collapsible groups; `DraftSheet` (Copy, Open in Gmail, no Send); `ProposalCard` (Confirm / Edit / Cancel); `AddedLine` with Undo |
| `ItemList` | optimistic delete → `dismiss_url`, toast with Undo for 5 s → `restore_url` |
| `ItemRow` / `ItemTile` | one line; tile tinted by source (derived from fields the API already sends) or a letter tile (Tools); overdue left bar; swipe left on touch; trash on hover or keyboard focus (it replaces the meta in place and is not clickable while hidden); description mounted on first open, `inert` while closed |
| `ItemDescription` | label/value grid (stacks under 440px), serif quotes with source line and Open link, link pills, tags, de-duplicated history timeline, fixture badge, action buttons |
| `States` | `SkeletonRows`, `ErrorLine` (with Retry), `EmptyLine`, `EmptyState` (one line + one chip), `OfflineLine`, `SectionHeading`, `Panel`, `PageHeader` |
| `Toast` | one at a time, polite live region, Undo button, a thin bar that drains over the Undo window |

## 6. Screens

- **Today:** title "Today", the IST date (from the device clock, re-read every minute) and a
  context line from the real data (“1 overdue · 1 deadline · 2 events today”); refresh button.
  Sections in API order (Overdue only when non-empty) as plain hairline lists with counts.
- **Find:** command box + Filters button (shows the number of active filters). Empty: one line and
  three example chips. File-search results list with a count. Answers show the sentence on the
  surface and sources in the description.
- **Revise:** title, "N courses across M terms", a term switcher (only when more than one term),
  course tiles (abbreviation, name, item count) in 2 columns (3 at ≥1024px), then Interview prep.
  An open pack has an "All courses" back button and collapsible groups.
- **Tools:** tools as one-line rows with a letter tile that open in a new tab ("Each opens in a new
  tab."); recent drafts open the draft sheet; "Drafts only. Nothing is ever sent from this app."
- **Settings:** grouped panels: Connected sources (status dot on each tile: green only for
  "Synced/Connected…", red for failures, amber for retrying, blue for syncing, grey otherwise; the
  meta text always states it), Account, Laptop helper, Notifications (permission asked only on
  tap), AI, Past briefs, Deleted items (Restore), Your data (Delete all, typed DELETE).

## 7. States

Loading = skeleton rows in the final layout; errors = one line with Retry; empty = one short line
(“Nothing due today.”, “No deleted items.”, “No tools configured yet.”); offline = a small warning
pill; success = toast or inline line, only after the backend answers.

## 8. Accessibility

Landmarks (`nav` Main/Tabs, `main#main`, skip link), one h1 per page, h2 per section, visible
focus ring, `aria-expanded`/`aria-controls` on rows, `inert` closed descriptions, labelled
icon-only buttons, polite live regions for results and toasts, 44px minimum targets, reduced
motion respected, contrast checked against AA for text tokens in both themes.

## 9. Known limits

- The command result is local to the tab; switching tabs clears it.
- Source identity on rows is inferred from fields the API already returns (Source/Where labels,
  kind); an explicit `source` field in the API would make it exact.
- The reference site's rendered (post-boot) design could not be inspected; see `UI_UX_AUDIT.md`.

## 10. Visual verification

`docs/screenshots/<page>-<WxH>-<light|dark>.png` for page ∈ today (first row open), find (after
"my CV", second result open), revise, pack (FSA pack, first row open), tools, settings (full page)
at 360×800, 390×844, 768×1024, 1024×768, 1440×900, 1920×1080, taken against the running dev
servers with dev login and fixture data. Horizontal overflow measured at 0px on all 72.
Note: full-page Settings captures show the fixed tab bar mid-page; that is a capture artefact.

## 11. v2 bold direction (supersedes the "restrained" visual rules above)

The owner rejected the minimal look ("Make the complex, fancy, beautiful, sexy style"). v2 keeps
every behaviour, API contract and accessibility rule in §1–§9 and replaces the visual language and
adds richer, data-honest experiences. Where this section conflicts with docs/UI_UX_PROMPT.md's "no
gradients / no glass" rules, this section wins.

### 11.1 Direction
Dark-first luxury (deep midnight ink `#07060f`) and an equally rich pearl/iridescent light theme
(`#f3f1fa`), both following the system setting. Signature gradient: electric violet → magenta →
amber (`--grad`). A slow CSS-only aurora (four radial blobs, transform-only, 38–60 s) plus SVG film
grain sits fixed behind everything (`.aurora` in the root layout). Content lives on glass
(`.panel`, `.list-plain`: translucent fill, `backdrop-filter: blur(22px) saturate(170%)`, hairline
border, inner top highlight, soft coloured shadow). Fonts (self-hosted by next/font): Bricolage
Grotesque (display, titles, numbers, wordmark), Geist (UI), Instrument Serif italic (verbatim
quotes only), Geist Mono.

### 11.2 Components
- **Shell:** floating glass rail (laptop) with a "Command palette" button, gradient icon tiles and a
  glowing gradient active indicator; phone: floating glass pill dock with a spring-sliding active
  bubble plus a round gradient palette button beside it. Pages fade/rise in on tab change.
- **Command orb:** glass bar with a gradient search glyph; on focus a rotating conic-gradient border
  (`@property --orb-angle`) and violet/magenta glow; shimmer sweep while a command runs.
- **Command palette (Ctrl/⌘K, rail button, phone FAB):** full-screen on phones, centred sheet on
  laptops. Sections: Ask (typed text), Suggestions, Recent searches (`/api/find/recent`), Quick
  actions (Find, Due this week, Revise a course, Add task → pre-fills "remind me to ", Block time →
  pre-fills "block "), Jump to. Combobox + listbox ARIA, ↑/↓/Home/End/Enter/Esc, focus trapped and
  restored. Everything runs through the tab's command box, so routing, the exact refusal, draft-only
  email and Confirm-before-calendar are unchanged. "/" still focuses the box.
- **Rows:** still one line (gradient source tile + title + one meta). Glass hover with inner
  highlight, springy press, spring expand of descriptions; quotes are glowing gradient-edged blocks
  in Instrument Serif; overdue rows get an amber→rose edge with glow.
- **Today:** hero (greeting + live IST clock, 64/96 px gradient "Today", IST date, count-up chips for
  overdue / today / coming up that scroll to their section), a gradient-bordered **Next up** card
  (nearest future `due_at`; countdown bar only inside 3 h), a horizontally scrolling **Your day**
  timeline (today's IST items with `due_at`, by hour, lane-packed pills, pulsing now marker), then
  the glass sections. All numbers come from `/api/today`.
- **Find:** gradient empty hero with source glyphs and example chips; results get a segmented
  type filter (All / Files / Emails / Notes / Meetings, with counts) that filters on the client and
  never re-queries; cited answers render in a gradient-bordered answer card with a source count.
  The refusal still renders exactly "Not found in the documents provided." and nothing else.
- **Revise:** course tiles are gradient glass cards (source-tinted) with hover tilt/lift and a
  relative-volume bar (items ÷ largest course in the term) plus the item count; term switcher is the
  segmented control; open packs have sticky glass group headers (`top: var(--sticky-top)` on
  phones, 0 on laptop; panels use `overflow: clip` so sticky works).
- **Tools:** app-launcher grid (64 px gradient app icons) plus four Quick actions cards. Delete =
  trash on hover/focus (laptop) or touch-and-hold edit mode with jiggle + Done (phone); both Undo.
- **Settings:** source-health board: ring (healthy ÷ total), one glass card per source with a
  coloured status glow and label (Healthy / Needs attention / Retrying / Syncing / Off / Unknown),
  tap a card to open its description. Other groups are glass panels.
- **Toasts:** dark glass pill with pop-in; Undo toasts have a glowing gradient drain bar; success
  (green glow) and error (rose glow) tones. Success toasts added for Refresh, Draft copied, Added to
  calendar, Device token created, Notifications on.
- **Micro-interactions:** `.press` squish on cards/tiles, chip hover lift + glow, staggered
  entrance (`.stagger`, CSS animation-delay from `--i`; runs once on mount, never on re-render).

### 11.3 Accessibility and limits
- Text tokens (AA on glass over the darkest/lightest aurora mix): dark `--text #f5f3ff`,
  `--text-muted #aca7ca` (≈7.5:1 on `#14112a`); light `--text #16132a`, `--text-muted #554f72`
  (≈7:1 on white glass). Gradient text uses light stops on dark (`#c4b5fd→#f0abfc→#fcd34d`) and
  dark stops on light (`#6d28d9→#be185d→#b45309`, each ≥4.5:1 on pearl) and is only used at ≥40 px.
  Primary buttons are white on `#6d28d9→#a21caf` (light) / `#7c3aed→#c026d3` (dark), ≥4.5:1.
  `--text-faint` is decorative only (chevrons, separators). UNVERIFIED: ratios were computed from
  token values, not measured with a contrast tool on every aurora position.
- `prefers-reduced-motion`: all animations and transitions are cut to ~0 (aurora, gradient pan,
  orb spin, stagger, page transition, jiggle, count-up skips straight to the value); Playwright
  checks the aurora, page and gradient-text durations.
- Focus rings, 44 px targets, one h1 per page, landmarks and live regions are unchanged.
- Tailwind note: the repo `.gitignore` contains `tools/`, which hid `src/app/(app)/tools` from
  Tailwind's automatic scan; `globals.css` registers it with `@source`.
- Performance: backdrop-filter is used on panels; on very old phones this may cost frames.

### 11.4 Verification
`web/tests/screenshots-v2.spec.ts` (mocked API, clock fixed at Mon 26 Oct 2026 10:20 IST) writes
`docs/screenshots/v2-{today,today-full,find,find-empty,palette,revise,tools,settings}-{390x844,1440x900}-{dark,light}.png`
against a production build on :3100, asserting zero horizontal overflow. `tests/app.spec.ts` covers
the palette, Find type tabs, reduced motion and overflow at 320/360/390/768/1024/1280/1440.

## 12. Courses tab

A fifth primary tab, **Courses**, sits between Today and Find (sidebar and the floating dock; the dock bubble width is `100% / --dock-n`). It mirrors Nexus: term chips (default = the term with the soonest upcoming lecture, else the latest) -> course cards (title, professor with initials avatar, "n lectures · n materials · n summaries", "Next: <label>", core/other badge) -> `/courses/[id]`, a single **Lecture** view (no tab bar): "Next up" card, Upcoming, Past (newest first), then a **Course-wide** group. A lecture row is one line (icon, "Lecture 3 · Wed 28 Oct", one meta: Summary / Upcoming / Cancelled). Its closed description shows, in order and only when non-empty: Pre-reads, Slides, Post-reads, Resources, Recording, Lecture summary (Circleback Markdown through a safe renderer: React text nodes only, http/https links with rel noopener, no raw HTML), then **My notes** with "Upload handwritten notes" (gallery) and "Take photo" (camera).
- Upload: the photo is redrawn on a canvas to <= 2000 px JPEG (q 0.85, which strips EXIF), sent as base64. HTTP 409 `consent_required` shows the Gemini free-tier notice with a required checkbox, then retries with `ai_consent: true`; 413/415/502 show calm messages with Retry.
- Note view: the ORIGINAL photo (click to enlarge) beside (>= 768 px) or above the typed transcription; plain typed text only, never redrawn handwriting: checkbox as ☐/☑ (aria-checked), box as a bordered block, tree as a ├─ └─ outline, diagram as node lines plus an "Arrows" list, table, italic drawing line, unknown blocks as "Unsupported block". `uncertain` blocks carry a "?" marker and the legend "Check against your original". Edit mode edits text, toggles checkboxes and deletes blocks; Save PATCHes `{blocks}`; Cancel restores. Delete uses `dismiss_url` with the 5 s Undo toast.
- `/courses/unsorted`: unmatched summaries with a course -> lecture picker (POST `/api/courses/lectures/{id}/summary`).
Tests: `web/tests/courses.spec.ts` (mocked), screenshots `docs/screenshots/courses-*.png` from `tests/courses-screenshots.spec.ts`.
