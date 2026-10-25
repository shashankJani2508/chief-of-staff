# Design tokens (web/)

The full spec (direction, tokens with values, typography, layout, components, states) is in
`docs/UI_UX_SPEC.md`. Tokens live in `src/app/globals.css` on `:root`, are redefined under
`prefers-color-scheme: dark`, and are exposed to Tailwind via `@theme inline`
(`bg-surface`, `bg-raised`, `bg-nav`, `text-muted`, `border-line`, `text-accent`, `font-display`…).

Rules:
- Components never use raw colours; use the semantic tokens.
- One-line rows: icon tile + truncating title + one tabular meta. Nothing else on the surface.
- v2 bold direction (docs/UI_UX_SPEC.md §11): glass panels on a CSS aurora, violet→magenta→amber
  gradient (`--grad`, `--grad-strong`, `--grad-text`), gradient source tiles (`--src-*` / `--src-*-2`).
  Status colours (warning = overdue, danger, success, info) are always paired with text.
- Gradient text only at display sizes (>= 40px); body text never sits directly on a gradient.
- Component classes (`.panel`, `.list-plain`, `.src-tile`, `.chip`, `.btn`, `.field`, `.kbd`,
  `.meta`, `.rows`) are in `@layer components`, so Tailwind utilities can override them.
- Fonts (Geist, Geist Mono, Bricolage Grotesque display, Instrument Serif for quotes) are self-hosted by `next/font`; nothing is fetched from a
  font CDN at runtime.
