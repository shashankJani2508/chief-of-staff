# Design tokens (web/)

The full spec (direction, tokens with values, typography, layout, components, states) is in
`docs/UI_UX_SPEC.md`. Tokens live in `src/app/globals.css` on `:root`, are redefined under
`prefers-color-scheme: dark`, and are exposed to Tailwind via `@theme inline`
(`bg-surface`, `bg-raised`, `bg-nav`, `text-muted`, `border-line`, `text-accent`, `font-display`…).

Rules:
- Components never use raw colours; use the semantic tokens.
- One-line rows: icon tile + truncating title + one tabular meta. Nothing else on the surface.
- Colour only for interaction (brick accent), status (warning = overdue, danger, success, info) and
  source identity (`--src-*`, tiles and dots only), and always paired with text.
- No gradients except the skeleton shimmer, no glass, no decorative badges or illustrations.
- Component classes (`.panel`, `.list-plain`, `.src-tile`, `.chip`, `.btn`, `.field`, `.kbd`,
  `.meta`, `.rows`) are in `@layer components`, so Tailwind utilities can override them.
- Fonts (Geist, Geist Mono, STIX Two Text) are self-hosted by `next/font`; nothing is fetched from a
  font CDN at runtime.
