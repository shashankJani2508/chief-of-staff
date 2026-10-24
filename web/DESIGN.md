# Design tokens (web/)

Defined in `src/app/globals.css` on `:root`, redefined under `prefers-color-scheme: dark`, and exposed to
Tailwind via `@theme inline` (e.g. `bg-surface`, `text-muted`, `border-line`, `text-accent`).

| Token | Tailwind | Use |
|---|---|---|
| `--surface` | `bg-surface` | page background |
| `--surface-raised` | `bg-raised` | command box, sheets, popovers |
| `--surface-sunken` | `bg-sunken` | hover, code, skeletons |
| `--text` / `--text-muted` | `text-text` / `text-muted` | body / meta, labels |
| `--border` / `--border-strong` | `border-line` / `border-line-strong` | dividers / chips |
| `--accent` (+ `-soft`, `-contrast`) | `text-accent`, `bg-accent` | the one interaction colour: active tab, primary buttons, links |
| `--warning` (+ `-soft`) | `text-warning` | overdue only |
| `--danger` (+ `-soft`) | `text-danger` | delete, errors |
| `--success` | `text-success` | "Added" confirmations |
| `--focus` | focus ring | 2px outline, offset 2px, on every `:focus-visible` |
| `--space-1..8` | 4px grid | spacing |
| `--radius-sm/md/lg` | 6/10/14px | buttons / box, sheets |
| `--shadow-1/2` | | command box / toast, popovers |
| `--dur-fast/base`, `--ease` | | 120/200ms; zeroed under `prefers-reduced-motion` |
| `--row-min` | | 44px minimum row height |
| `--tabbar-h` | | 56px bottom tab bar (phone) |

Rules: one-line rows (icon 18px, truncating title, right-aligned tabular meta), no gradients except the
skeleton shimmer, no decorative badges, colour only for interaction, status, overdue and source identity.
Typography is the system font stack (no web fonts fetched at runtime).
