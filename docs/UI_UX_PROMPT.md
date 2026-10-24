# CHIEF OF STAFF — UI/UX EXCELLENCE PROMPT (from Shashank, 24 Oct 2026)
## Reference: https://5aitec.com/
## Objective: Build a distinctive, production-quality personal Chief of Staff experience

This file records Shashank's UI/UX brief. It is binding for all UI work, alongside CLAUDE.md.

---

# BLOCK 1 — ROLE

Act as: (1) a world-class product designer of productivity products, personal operating systems, research tools and AI-native apps; (2) a senior UI/UX engineer who turns a visual direction into a consistent, maintainable, responsive design system; (3) a design-systems architect (reusable components, tokens, interaction patterns, responsive rules); (4) a senior frontend engineer improving an existing Next.js + TypeScript + Tailwind + shadcn/ui app without breaking it; (5) a meticulous QA engineer verifying behaviour, accessibility, performance and data safety are preserved.

Benchmark: the quality of the experience at https://5aitec.com/. Not another generic AI dashboard. An exceptional, polished Chief of Staff that feels designed by a highly capable founder who cares about details. Quality should show in: first-open feel; typography and hierarchy; whitespace and rhythm; precise alignment and spacing; mobile and desktop navigation; progressive disclosure; design of rows, search results, source references and expandable descriptions; loading/empty/error/success/confirmation states; responsiveness of every control; consistency across tabs; smooth, restrained animation; speed and reliability; absence of unnecessary elements.

Not an admin panel, ERP, CRM, or chatbot wrapped in a dashboard. A private, personal Chief of Staff used throughout the day: intelligent, personal, quiet, confident, precise, exceptionally well crafted.

Working philosophy: designer-engineer, not code generator. Inspect before changing. Understand before refactoring. Design before implementing. Reuse before rebuilding. Test before declaring success. Make design decisions independently (don't ask about margins, radii, icon sizes). Never sacrifice functionality for appearance.

# BLOCK 2 — CONTEXT

## 2.1 Understand the existing application first
Private single-user app for Shashank Jani (MBA, MESA School of Business), centralising Nexus, Gmail, Drive, Calendar, laptop folders, Granola (if supported), Keep (if supported), tasks, reminders, research, revision packs and personal AI tools. Laptop and phone. Stack: Next.js App Router/TS/Tailwind/shadcn/ui; Python FastAPI; PostgreSQL + pgvector; BM25 + vector + RRF; installable PWA; cloud backend + laptop helper. Read CLAUDE.md, docs/BUILD_PROMPTS.md, docs/PROGRESS.md. Inspect routing, component structure, styling, tokens, tests. Determine what actually exists; preserve working behaviour; report differences.

## 2.2 Information architecture
Primary nav: Today, Find, Revise, Tools. Settings via icon, not a fifth tab. One unified command box at the top of every primary tab, accepting natural language ("What's due today?", "Where is my FSA report?", "What discount rate did we use in the model?", "Revise Term 1 marketing.", "Prepare me for Thursday's interview.", "Remind me to email the professor tomorrow.", "Block two hours on Saturday for revision.", "Draft a reply to this email.", "Open my cricket optimizer."). The backend router decides. Support the router's real output states incl. ambiguous and unclear. Don't invent backend behaviour for visuals.

## 2.3 Mandatory interaction rules
Progressive disclosure: every list item has one surface line = TYPE ICON + SHORT TITLE + AT MOST ONE SMALL METADATA FIELD. Description closed by default; opens on tap/click; contains source, location, exact citation/quote, timestamps, links, AI description, tags, sync info, history. Items shown by default; user can dismiss (hide in app only, never delete/modify the source) with Undo. No Keep button. Email draft-only, never sent. Calendar events only after explicit confirmation. All dates/times in Asia/Kolkata (IST). Insufficient evidence → exactly: `Not found in the documents provided.` (never change).

## 2.4 Visual reference: 5aitec.com
Inspect the actual rendered site (browser, screenshots), not text/search/assumptions: initial viewport, full layout, header/nav, typography, colours/contrast, backgrounds, spacing/alignment, content presentation, image treatment, buttons, hover/focus/active, scrolling, transitions/animations, responsive behaviour, mobile vs desktop, use of emphasis. Record findings in a short design-audit doc before implementing. Distinguish verified observations from interpretations. If something can't be inspected, say exactly what. Don't block the project on it.

## 2.5 Translate, don't copy
It's a founder's personal site; Chief of Staff is an operational app. Translate design quality, not structure: identity, editorial hierarchy, controlled typography, deliberate whitespace, strong grouping, text/imagery relationship, primary vs secondary actions, presentation of selected content, personal tone, controlled motion, memorable rhythm — only if actually present on the live site. E.g. editorial hierarchy → clearer Today sections; project presentation → better revision-pack groupings; spacing → calmer search; identity → recognisable command box and shell. Don't turn it into a portfolio; don't copy content, logo, brand, photos, projects; no marketing landing page.

## 2.6 Desired character
Distinctive not distracting; premium not luxury-pretend; minimal not empty; expressive without losing density; AI-native without AI-decoration clichés; personal without greeting fluff; fast without feeling unfinished; functional without looking like an internal admin tool. Don't assume dark or white — decide from the reference and product. Both light and dark themes with one identity.

# BLOCK 3 — TASK (stages in order; don't skip inspection; don't start by replacing the frontend)

## STAGE 1 — Repository audit and design reconnaissance
A. Inspect CLAUDE.md, BUILD_PROMPTS.md, PROGRESS.md, frontend sources, layout/nav, CSS/Tailwind config, shared components, routing, API client and loading states, PWA/responsive config, tests/scripts, package.json. Determine: existing screens, reusable components, what works, what's a stub, existing tokens, whether light/dark work, mobile nav works, command box implemented, descriptions accessible, delete/Undo work, which visual defects are fixable without touching logic. Record findings.
B. Inspect 5aitec.com and create docs/UI_UX_AUDIT.md: verified visual observations; verified interactions; responsive behaviour inspected; principles worth translating; differences from this product; what not to copy; inspection limitations. Concise. Don't invent CSS values, colours, fonts, timings, breakpoints you didn't verify.
C. Before component code, write a brief visual-system proposal: personality, colour, typography, spacing, navigation/layout, component shape/surfaces, interaction philosophy, motion, mobile adaptation, accessibility — each with functional justification (e.g. why the command box is prominent, why progressive disclosure, why metadata is quieter than titles). No decoration to fill space.

## STAGE 2 — Coherent design system
A. Tokens: page backgrounds, primary/secondary surfaces, nav surfaces, primary/secondary text, muted metadata, borders/separators, focus, primary action, success/warning/error/info, hover/pressed, light + dark. Restrained base palette, coherent accent. Semantic tokens, no scattered hex. Consistent status meaning; never colour alone. Also tokens for font families, heading/body/metadata sizes, weights, line heights, letter spacing, spacing scale, radii, borders, shadows, z-index, durations, easing, focus ring. clamp() only where it helps. Small text stays readable. Strong contrast both themes.
B. Typography styles: page title, section heading, item title, command input, body, item description, source/citation text, metadata, buttons/nav labels. Use verified reference typography as inspiration; if unavailable/illegal, choose a reliable alternative; no unnecessary runtime font dependency; few typefaces. Quotes, paths, filenames, timestamps, long titles stay readable.
C. Layout tokens: shell spacing, nav width, content width, gutters, section spacing, row heights, command-box dimensions, description spacing, dialog sizes, safe areas. Common grid; consistent alignment across tabs.
D. Reusable components (follow repo conventions; don't duplicate; no big abstraction framework): AppShell, DesktopSidebar, MobileTabBar, TopBar, CommandBar, CommandSuggestions, PageHeader, SectionHeading, ItemRow, ItemDescription, SourceReference, CitationBlock, SourceStatusRow, FilterPopover, SearchResults, RevisionPack, PackGroup, ActionDraft, ConfirmDialog, UndoToast, EmptyState, LoadingSkeleton, InlineError, ConnectionStatus, SettingsSection.

## STAGE 3 — Shell and navigation
A. Desktop: left sidebar that feels designed — simple distinctive identity, Today/Find/Revise/Tools, Settings in a secondary position, clear active state, accessible labels/focus, consistent icons (existing icon library, no emoji nav). Narrow; don't waste space on branding. Main content with consistent alignment and comfortable reading width; don't stretch short content on huge monitors; use extra width only where useful (e.g. detail panels).
B. Mobile: genuine mobile experience: bottom nav for 4 tabs, one-handed, safe areas, command box doesn't take over the first screen, 44px targets, no horizontal overflow, graceful truncation, readable descriptions, reachable actions, drawers/dialogs fit, reliable touch delete, keyboard never hides the command input/submit. No sidebar squeezed into a header. Sticky elements don't cover content.
C. Breakpoints from actual need. Test 360×800, 390×844, 768×1024, 1024×768, 1440×900, 1920×1080 plus intermediate widths.

## STAGE 4 — Command box
A. Clearly identifiable, not a giant hero; communicates where to type, natural language accepted, how to submit, processing, clarification needed, result arrived. Clear boundary, spacing, visible focus. No permanent helper paragraphs. Compact.
B. Preserve routing contract. Empty/whitespace input, Enter submit, Shift+Enter if multiline, loading/disabled, errors, ambiguous, unclear, keyboard navigation through alternatives, clear/edit query. Prevent duplicate submissions. Don't discard a command on tab change unless intended. No frontend-only router.
C. Ambiguous: show alternatives as compact, differentiated choices (e.g. "FSA" → Find FSA files / FSA deadlines). Only router-returned or contract-derived alternatives. Unclear: existing clarification message + choices. Keyboard accessible. Never expose router JSON/debug in production.

## STAGE 5 — Today
A. Restrained header: "Today", current IST date from real time logic, minimal context line where appropriate (no hardcoded date, no random greeting). Sections: Overdue (only if non-empty), Today, Coming up, Week ahead (Mondays). No big card per section; strong labels, subtle separators, consistent rows; calm with many items.
B. Rows: one line — icon, title, at most one metadata. No multi-line descriptions, multiple badges, status paragraphs or per-row secondary buttons. Subtle clear affordance; title most prominent; metadata quieter but readable; long titles truncate without breaking metadata; deliberate narrow-screen rule; never hide critical deadline info.
C. Description: course/category, original source, source link, due-date history, reminder time, change info, extra text — only applicable fields, nothing invented, no fabricated links. Closed by default; keyboard and pointer; correct expanded-state ARIA; subtle transition; no accidental accordion behaviour.
D. Delete/Undo: swipe-left on touch; trash on hover plus accessible alternative on desktop (hover not the only way); sensible threshold, clear feedback; remove from list; Undo toast 5 s; Undo restores; never delete the source; cancel in-app reminder per backend. Consistent across tabs.

## STAGE 6 — Find
A. Results as the standard one-line component (icon, title, e.g. "edited 12 Oct"); real data or labelled dev fixtures only; compact, scannable; no card per document; consistent type icons; clear distinctions between result types.
B. Filters behind one Filter control (source, doc type, course, term, date — only what the backend honours); accessible popover/sheet; visible active indicator; clear filters.
C. Recent searches: last five when the box is focused and empty, only with existing persistence; concise; never permanently occupying space; never stored insecurely.
D. Answers: answer sentence on the surface, full source in the description, actionable links, location + verbatim quote, answer clearly distinct from evidence; no decorative citation badge substitutes. Refusal exactly `Not found in the documents provided.` with nothing appended; never shown as a success.
E. Skeleton rows while loading; no empty flash; failures don't imply "no matches"; contextual retry; a failed source doesn't break others; never fall back to fixtures for a failed real query.

## STAGE 7 — Revise
A. Pack: term, course, relevant docs, item count, verified key points, groupings. Real course/term. Clear header, no giant stat cards; documents are the content.
B. Fixed group order (Key points when enough verified points survive; Pre-reads; Session notes; Slides; Assignments & submissions; …); hide empty groups; one-line rows; no invented key points; verified point on surface, source quote in description; hide unsupported group.
C. Interview prep: relevant docs, latest CV (existing logic), projects, company mentions, past notes; structured and readable; nothing invented; keep the clarification flow; any calendar event follows confirmation rules.

## STAGE 8 — Tools
Lightweight directory of his own tools, not a marketplace or noisy gallery. Real name, useful icon/mark if available, short verified description, clear open interaction, source link. One-line principle in lists. Nothing invented. Opening uses the verified destination; say when it opens a new tab; no fake success; keyboard + focus.

## STAGE 9 — Drafts and confirmations
A. Email drafts only: never imply sent. Recipient, subject, body, source context, Copy / Open in Gmail if supported; editable fields distinct from read-only metadata; no invented recipients; no Send button; no send permission.
B. Calendar: readable preview before creation (title, date, start, end, timezone, supported fields); clear Confirm and Cancel; nothing created before Confirm; show the real backend result afterwards; no premature success.
C. Confirmation dialogs explain what is approved; concise; name the action (not "Continue"); obvious safe cancel; no dialogs for harmless navigation.

## STAGE 10 — Settings
Organised utility area, grouped sections.
A. Connected sources: compact rows with name + status; details on interaction (last success, last error, indexed count, scope/access status, connect/retry controls). Distinguish connected/healthy, syncing, failed, not configured, not available on this account, disabled. Never "healthy" just because a row exists.
B. Notifications: enable, subscribe this device, send test, show support. Real feedback; never request permission on page load; explain unsupported/denied.
C. Deleted items: restorable list, same row hierarchy; restoring never touches sources.
D. Delete all my data: type DELETE; clearly separated; strong but restrained warning; impossible to trigger accidentally; keep existing auth, API, confirmation and logout semantics.

## STAGE 11 — Motion
Only where it explains a state change or improves perceived speed: hover, focus, press, description expand/collapse, menus, Undo toasts, tab changes, suggestions, async loading/completion. Prefer CSS; no animation framework for a few transitions. Shared timing tokens (quick for controls, slightly longer for structure); immediate not theatrical; don't animate every row on every render. Respect prefers-reduced-motion; never rely on motion alone; no flashing or continuous decoration.

## STAGE 12 — System states
A. Loading: immediate skeletons, preserved layout space, command box usable, no fake completed data.
B. Empty: one short useful line ("Nothing due today.", 'Nothing matched "FSA".', "No deleted items.", "No tools configured yet."); no illustrations, marketing or onboarding panels.
C. Errors: understandable, no stack traces or sensitive data, retry where supported, source failures isolated, no stale/invented data shown as current.
D. Success: concise confirmation (dismissed + Undo, draft saved, event created after confirm, test notification per backend, source updated); never before the result is known.
E. Long content: long titles, course names, multiple citations, long paths, long quotes, many results, several expanded descriptions, long subjects, overdue items, empty/partially connected sources — design stays coherent.

# BLOCK 4 — RULES (override design impulses)
4.1 Never break working code: read CLAUDE.md/PROGRESS.md; inspect first; smallest safe path; small steps; run lint, type-check and relevant tests after each step; fix regressions; commit via the repo workflow; never silently remove a feature; no full frontend rewrite; no unrelated backend changes or refactors; deliberate shared-API changes only; if a step fails twice, stop and return to last known-good; never claim a test passed without running it.
4.2 Preserve architecture: existing stack, installed shadcn/ui and icon library; no new component/state/CSS/animation/icon framework for fashion; before any dependency check need, maintenance, compatibility, bundle cost, and explain; pin versions.
4.3 Preserve backend contracts: no changes to endpoints, schemas, migrations, auth, OAuth scopes, encryption, connectors, ranking, citation validation, reminders, calendar confirmation, draft-only email, deletion semantics, retention. Document backend limitations rather than faking them. No manufactured data.
4.4 No hallucinated UI data: never invent deadlines, events, emails, results, document names, contents, citations, tool URLs, integration statuses, preferences or completed operations. Dev fixtures only via the established mechanism, labelled dev-only, never in production.
4.5 One-line item principle always; no multi-line cards; works with very large lists.
4.6 No decorative clutter: no unnecessary gradients, floating orbs, heavy glassmorphism, big blurred shapes, meaningless charts, AI mascot, empty-state illustrations, excessive shadows/pills/badges, emoji nav, marketing headlines, fake activity/notifications/confidence scores, or cards repeating nearby info.
4.7 Performance/maintainability: minimal client JS; server components where appropriate; avoid re-renders and repeated fetches; avoid layout shift; respect caching/API patterns; semantic HTML; global tokens; typed props; no business logic in styling components; no needless state machines.
4.8 Accessibility (practical WCAG 2.2 AA): landmarks, heading hierarchy, visible focus, full keyboard nav, accessible dialogs, correct ARIA (only where needed), names for icon-only controls, contrast, reduced motion, screen-reader announcements for async changes, 44px targets, clear labels/errors.
4.9 Respect the reference: inspect it; original interface; don't copy branded assets/content; don't invent its details; mark unverifiable ones.
4.10 Security/privacy: no secrets/tokens/emails/document contents in frontend logs; no backend traces; don't change auth/allowlist; no sensitive browser storage; never make delete/send/calendar more permissive.

# BLOCK 5 — OUTPUT
5.1 Improved interface in the repo: shared design system + shell, desktop nav, mobile nav, command box, Today, Find, Revise, Tools, Settings, rows/descriptions, dialogs/Undo, loading/empty/error/success states. Not just the first screen. Don't fabricate functional success for screens without backing functionality.
5.2 Docs: docs/UI_UX_AUDIT.md (reference inspection + repo findings), docs/UI_UX_SPEC.md (direction, tokens, typography, spacing, colour roles, navigation, responsive, component conventions, states, accessibility — matching the code), docs/PROGRESS.md (what changed, files, tests and results, known issues, unverified reference details, next step).
5.3 Visual verification at the listed viewports, light and dark; check alignment, spacing, wrapping, overflow, inconsistencies, sidebar proportions, mobile nav collisions, modal clipping, command-box visibility, expanded descriptions, long titles, empty/error states. Say so if screenshots couldn't be taken.
5.4 Engineering verification: lint, type-check, unit, component, Playwright/e2e, production build. Dev server starting ≠ passing build. Report real counts. No real external calls in tests.
5.5 Final plain-English report: design direction; what changed; responsive behaviour verified; accessibility; exact test counts; key files changed; known issues; unverified details; how to run.

Definition of done: reference + repo inspected; direction documented; coherent design system; desktop + mobile nav correct; all four tabs share one language; command box primary; one-line rows; descriptions open/close; delete/Undo semantics preserved; Find keeps citations + exact refusal; Revise respects evidence + grouping; Tools shows only real configured tools; Settings reflects real states; email draft-only; calendar needs Confirm; coherent light/dark; no overflow at tested viewports; keyboard + focus; reduced motion; lint/type-check/tests/build run with real results; no backend broken; docs match implementation. If something can't be completed because functionality doesn't exist, say so; don't fake it.

# BLOCK 6 — EXAMPLES (acceptance examples, not permission to add fake data)
1. First opening — Poor: giant welcome banner, four stat cards, gradients, long explanation, illustration, competing buttons, fake activity. Expected: opens straight into a clean Today; date and heading clear; command box easy to find; next actions scannable; consistent section hierarchy; enough whitespace without decorative scrolling; distinctive identity, not a marketing page.
2. Quiet item — surface `⏰ Case 4 submission    Fri · 5:00 PM` with no paragraph or button. Click → Course / Source (Nexus › … › Case 4) / Reminder / History / [Open source ↗]. Only real data; opens smoothly, aligned, readable on a narrow phone.
3. Search — "Where is my CV?" → unobtrusive loading → compact rows (CV v3, CV v2, "Updated CV attached"). Opening shows real path, verified AI description, modified time, valid link. No imaginary files.
4. Evidence — "What was the final discount rate?" with evidence only "We discussed whether to use 11% or 12%…" → exactly `Not found in the documents provided.` No animated panel or speculation. Supported answers: sentence on the surface, real source + exact location + verbatim quote in the description.
5. Ambiguous — "FSA" → short choices "Find FSA files" / "FSA deadlines" as intentional controls, not huge cards; tap or keyboard runs the existing flow.
6. Mobile (390 px) — no sidebar; command area fits; heading readable; titles truncate; metadata understandable; descriptions within viewport; bottom nav usable; safe areas; no horizontal scroll; nothing hidden behind sticky elements; designed, not compressed.
7. Dark mode — complete system via semantic tokens, not inversion; descriptions, quotes, metadata, menus, dialogs keep contrast; no glowing neon; identity recognisable in both themes.
8. Calendar confirmation — "Block Saturday, 10 AM–12 PM, for revision." → clean preview from actual interpreted values; specific Confirm and obvious Cancel; nothing created before Confirm; success only after the backend confirms.
9. Failed source — Drive down, Gmail fine → show Gmail results, communicate the Drive failure in the source-status area, retry only if supported, never pretend Drive has no matches.
10. Polished vs generic — judge by: purpose obvious in seconds; attention order right; no unnecessary reading; consistency; expected interactions; calm under density; works on phone and laptop; sources/permissions/action boundaries clear; codebase sustains future screens.

FINAL INSTRUCTION: read docs and inspect the repo; inspect https://5aitec.com/ with the tools genuinely available; produce the audit and a short plan; implement in small tested steps; don't stop at a mood board or mockup; don't rewrite from scratch; don't modify unrelated backend; continue until definition-of-done checks are verified or a blocker is documented; preserve features, report real results, explain key decisions in plain English. The deliverable is the working app with a distinctive, carefully crafted, responsive interface.
