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
