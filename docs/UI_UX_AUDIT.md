# UI/UX audit (24 Oct 2026)

Two parts: the reference site (https://5aitec.com/) and the existing `web/` app. Verified facts are
kept apart from interpretation. Anything I could not check is listed under "Limitations".

## 1. Reference: https://5aitec.com/

### How it was inspected
- Playwright (Chromium, headless) from `web/node_modules`, at 1440×900 and 390×844, light and dark
  `prefers-color-scheme`, waiting up to 25 s; plus the Claude desktop browser pane at 800×600.
- Computed styles read from the live DOM with `getComputedStyle`.
- Scrolling by mouse wheel, and a hover attempt on the first link.

### Verified observations
- **First screen is a boot/loading screen**, identical at 1440 and 390 wide and in both colour
  schemes: a warm brick-red field inside a rounded "CRT monitor" frame on near-black, a large serif
  italic "5AITEC" wordmark next to a line-art portrait, a monospace/bitmap line "Portfolio,
  Version 1.0", a segmented progress bar, and a monospace footer line. Text is cream on brick.
- At 390 wide the same composition is scaled down and the frame follows the phone shape (tall
  rounded rectangle); the footer line wraps onto two lines.
- **Body typography (DOM):** every text element reports `font-family: "STIX Two Text"`, 16px/24px,
  weight 400, colour `rgb(252, 249, 243)` (a warm cream). `body` background is `rgb(0, 0, 0)`.
- **Structure (DOM, accessible layer):** a "Skip to content" control; a `nav` with Home, Work,
  About, Connect and "Say hi"; an `h1` ("Hi, I'm 5aitec …"); sections "Work" (a project carousel
  with "Previous project" / "Next project" buttons and per-project buttons labelled like
  "View project: ShopOS Commerce AI - Active - 2025"), "12 Years of Building in the Trenches"
  (short single-sentence paragraphs), and "Connect" (email, X, Instagram, LinkedIn, an
  Accessibility Statement link). External links carry `aria-label`s such as "… opens in new tab".
- The page scrolls inside a fixed `#scroll-container` with the Lenis smooth-scroll classes
  (`lenis lenis-stopped`); its scroll height was 2700px at 1440×900.
- The content that sighted users see is drawn by a WebGL shader (`window.__SHADER_HOME_CONTENT__`
  holds the document); the DOM text above is the accessible mirror.

### Verified interactions
- While the boot screen is shown, the scroll container is stopped (`lenis-stopped`) and intercepts
  pointer events, so wheel scrolling and hover did nothing visible.

### Limitations (could not inspect)
- In every environment available (headless Chromium with and without SwiftShader WebGL, and the
  desktop browser pane), the boot progress bar stalled at roughly three-quarters and the real
  site never rendered. A headed browser could not be launched here. So the following are
  **UNVERIFIED**: the rendered home/work/about layouts, hover/focus/active states, transitions and
  timings, responsive breakpoints, image treatment, and how colour is used after the boot screen.
- No colour values were measured from pixels; "brick red" and "near-black" describe the
  screenshots only. The cream text colour and STIX Two Text are the only exact values verified.

### Interpretation (principles worth translating)
- A strong, recognisable identity built from very few ingredients: one serif, one warm accent,
  cream on dark, a monospace voice for system text. Personal, not corporate.
- Editorial hierarchy through type rather than boxes: short sentences, generous space, one size.
- Care for accessibility under a heavy visual layer (skip link, labelled controls, a statement).

### What not to copy
- The boot screen, CRT frame, shader rendering, smooth-scroll hijacking, portrait, wordmark,
  carousel and any content. A Chief of Staff must open instantly into Today; a loading theatre or
  scroll-jacking would fight the "under 1 minute" goals and the reduced-motion rule.

### Differences from this product
The reference is a portfolio read once; Chief of Staff is a dense tool used many times a day on a
phone and a laptop. So the identity is translated into: a serif for page titles and verbatim
quotes, a brick accent, a cream "paper" light theme and a warm-ink dark theme, quiet sans-serif UI
text, and one-line rows. Nothing decorative.

## 2. Repository audit (web/ before this pass)

- **Screens:** `/today`, `/find`, `/revise`, `/tools`, `/settings`, `/share` (share target), `/login`.
  All are client components that call the FastAPI backend through the `/api/*` rewrite.
- **Shared components:** `AppShell` (auth guard, sidebar ≥768px, bottom tabs <768px, Settings
  icon), `CommandBox` (POST `/api/command`, recent searches on Find), `ResultView` (renders each
  router result type: message, refusal, chips, items, answer, pack, draft, proposal, added),
  `ItemList` (optimistic delete + 5 s Undo), `ItemRow` (one line, swipe/trash), `ItemDescription`,
  `States`, `Toast`.
- **Worked already:** tab switching, auth redirect, row open/close with `aria-expanded`, delete and
  Undo, exact refusal line, chips, filters, draft sheet (no Send), proposal Confirm/Cancel,
  Delete-all with typed DELETE. 6 mocked Playwright tests covered these.
- **Tokens:** a small semantic set in `globals.css` with a dark override; system fonts.
- **Visual defects found:** generic system typography and blue accent (no identity); flat page
  titles; rows with 18px bare icons and no source identity; descriptions as a plain grey rule;
  sections as uppercase grey labels only; skeleton/empty states as single grey lines; Settings as
  stacked bare buttons; command box with no shortcut or focus affordance; the description content
  unmounted instantly on close (no close animation); duplicate history lines shown twice.
- **Behaviour gaps (fixed in this pass, UI only):** a double Enter could send the command twice;
  a Settings source row with an unrecognised status could not be told apart from a healthy one.
- **Not changed:** API contracts (`src/lib/types.ts`), auth, the service worker, the routing
  contract, and all backend behaviour.
