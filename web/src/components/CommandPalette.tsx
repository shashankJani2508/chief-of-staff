"use client";
/**
 * Full-screen command palette (Ctrl/Cmd+K, the sidebar button, or the floating button on phones).
 * Sections: Ask (what you typed), Suggestions, Recent searches (GET /api/find/recent), Quick actions
 * and Jump to. Everything it runs goes through the tab's command box (runCommand / fillCommand), so
 * routing, refusals and confirmations behave exactly as when typing in the box.
 * Keyboard: Up/Down move, Enter runs, Escape closes; focus returns to where it was.
 */
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  CalendarPlus,
  CalendarRange,
  CircleCheck,
  CornerDownLeft,
  GraduationCap,
  History,
  Search,
  Settings,
  Sparkles,
  Wrench,
  X,
  type LucideIcon,
} from "lucide-react";
import { api } from "@/lib/api";
import { SUGGESTIONS, fillCommand, runCommand } from "./CommandBox";

interface Option {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: LucideIcon;
  tone: string; // data-src palette for the tile
  run: () => void;
}

const GO: { href: string; label: string; icon: LucideIcon; tone: string }[] = [
  { href: "/today", label: "Today", icon: CalendarDays, tone: "calendar" },
  { href: "/courses", label: "Courses", icon: GraduationCap, tone: "granola" },
  { href: "/find", label: "Find", icon: Search, tone: "nexus" },
  { href: "/revise", label: "Revise", icon: BookOpen, tone: "drive" },
  { href: "/tools", label: "Tools", icon: Wrench, tone: "keep" },
  { href: "/settings", label: "Settings", icon: Settings, tone: "laptop" },
];

export function CommandPalette({ open, onClose, tab }: { open: boolean; onClose: () => void; tab: string }) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [recent, setRecent] = useState<string[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  const uid = useId();

  useEffect(() => {
    if (!open) return;
    returnTo.current = document.activeElement as HTMLElement | null;
    queueMicrotask(() => {
      setQuery("");
      setActive(0);
    });
    const html = document.documentElement;
    const prevOverflow = html.style.overflow;
    html.style.overflow = "hidden";
    requestAnimationFrame(() => inputRef.current?.focus());
    api
      .get<string[]>("/api/find/recent")
      .then((r) => setRecent(Array.isArray(r) ? r.slice(0, 5) : []))
      .catch(() => setRecent([]));
    return () => {
      html.style.overflow = prevOverflow;
      const el = returnTo.current;
      if (el && el.isConnected && el.id !== "command-box") el.focus?.();
    };
  }, [open]);

  const options = useMemo<Option[]>(() => {
    const close = (fn: () => void) => () => {
      onClose();
      // let the overlay unmount (and focus settle) before the command box takes over
      setTimeout(fn, 30);
    };
    const go = (href: string, then?: () => void) =>
      close(() => {
        router.push(href);
        if (then) setTimeout(then, 250);
      });
    const q = query.trim();
    const match = (s: string) => !q || s.toLowerCase().includes(q.toLowerCase());
    const out: Option[] = [];
    if (q) out.push({ id: "ask", group: "Ask", label: q, hint: "Send", icon: Sparkles, tone: "nexus", run: close(() => runCommand(q)) });
    for (const s of SUGGESTIONS[tab] ?? SUGGESTIONS.today)
      if (match(s) && s !== q) out.push({ id: `s:${s}`, group: "Suggestions", label: s, icon: Sparkles, tone: "none", run: close(() => runCommand(s)) });
    for (const r of recent)
      if (match(r) && r !== q) out.push({ id: `r:${r}`, group: "Recent searches", label: r, icon: History, tone: "laptop", run: close(() => runCommand(r)) });
    const actions: Omit<Option, "group">[] = [
      { id: "a:find", label: "Find a file or answer", icon: Search, tone: "nexus", run: go("/find", () => fillCommand("")) },
      { id: "a:due", label: "Due this week", icon: CalendarRange, tone: "calendar", run: close(() => runCommand("what's due this week")) },
      { id: "a:courses", label: "Open Courses", icon: GraduationCap, tone: "granola", run: go("/courses") },
      { id: "a:revise", label: "Revise a course", icon: BookOpen, tone: "drive", run: go("/revise") },
      { id: "a:task", label: "Add task", hint: "remind me to…", icon: CircleCheck, tone: "granola", run: close(() => fillCommand("remind me to ")) },
      { id: "a:block", label: "Block time", hint: "block…", icon: CalendarPlus, tone: "gmail", run: close(() => fillCommand("block ")) },
    ];
    for (const a of actions) if (match(a.label)) out.push({ ...a, group: "Quick actions" });
    for (const g of GO)
      if (match(g.label) && !`/${tab}`.startsWith(g.href))
        out.push({ id: `g:${g.href}`, group: "Jump to", label: g.label, icon: g.icon, tone: g.tone, run: go(g.href) });
    return out;
  }, [query, recent, tab, onClose, router]);

  const current = Math.min(active, Math.max(0, options.length - 1));

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${current}"]`)?.scrollIntoView({ block: "nearest" });
  }, [current]);

  if (!open) return null;

  const groups: { name: string; items: (Option & { index: number })[] }[] = [];
  options.forEach((o, index) => {
    let g = groups.find((x) => x.name === o.group);
    if (!g) groups.push((g = { name: o.group, items: [] }));
    g.items.push({ ...o, index });
  });
  const listId = `${uid}-list`;
  const optId = (i: number) => `${uid}-opt-${i}`;

  return (
    <div
      className="palette-overlay fixed inset-0 z-[60] flex items-stretch justify-center md:items-start md:px-6 md:pt-[11vh]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        data-testid="command-palette"
        className="palette-panel glass-pop pt-safe flex w-full flex-col overflow-hidden md:max-h-[72vh] md:max-w-[640px] md:rounded-[var(--radius-xl)]"
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.preventDefault();
            onClose();
          } else if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((current + 1) % Math.max(1, options.length));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((current - 1 + options.length) % Math.max(1, options.length));
          } else if (e.key === "Home") {
            setActive(0);
          } else if (e.key === "End") {
            setActive(options.length - 1);
          } else if (e.key === "Enter") {
            e.preventDefault();
            options[current]?.run();
          } else if (e.key === "Tab") {
            // focus trap: only the input and the close button are tabbable
            const els = [inputRef.current, document.getElementById(`${uid}-close`)].filter(Boolean) as HTMLElement[];
            const i = els.indexOf(document.activeElement as HTMLElement);
            e.preventDefault();
            els[(i + (e.shiftKey ? -1 : 1) + els.length) % els.length]?.focus();
          }
        }}
      >
        <div className="flex items-center gap-2 border-b border-line px-3 py-2.5">
          <span aria-hidden className="bg-grad flex size-9 shrink-0 items-center justify-center rounded-xl text-white shadow-[0_8px_20px_-8px_var(--glow)]">
            <Sparkles className="size-[17px]" />
          </span>
          <input
            ref={inputRef}
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={options.length ? optId(current) : undefined}
            aria-autocomplete="list"
            aria-label="Type a command or search"
            data-testid="palette-input"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            placeholder="Ask, find, or jump to…"
            autoComplete="off"
            enterKeyHint="go"
            className="h-12 min-w-0 flex-1 bg-transparent px-1 text-[17px] text-text placeholder:text-muted focus:outline-none focus-visible:outline-none"
          />
          <button
            id={`${uid}-close`}
            type="button"
            aria-label="Close command palette"
            onClick={onClose}
            className="flex size-11 shrink-0 items-center justify-center rounded-full text-muted transition-colors hover:bg-sunken hover:text-text"
          >
            <X aria-hidden className="size-[18px]" />
          </button>
        </div>

        <div ref={listRef} id={listId} role="listbox" aria-label="Commands" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 py-2">
          {options.length === 0 && <p className="px-3 py-6 text-center text-sm text-muted">No matches. Press Enter on a typed question to ask it.</p>}
          {groups.map((g) => (
            <div key={g.name} role="group" aria-labelledby={`${uid}-${g.name}`} className="pb-1.5">
              <p id={`${uid}-${g.name}`} className="px-3 pb-1 pt-2.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
                {g.name}
              </p>
              {g.items.map((o) => {
                const on = o.index === current;
                const Icon = o.icon;
                return (
                  <div
                    key={o.id}
                    id={optId(o.index)}
                    role="option"
                    aria-selected={on}
                    data-index={o.index}
                    className="palette-option flex min-h-12 cursor-pointer items-center gap-3 rounded-[14px] px-2.5 text-[15px] transition-colors"
                    onMouseMove={() => !on && setActive(o.index)}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={o.run}
                  >
                    <span aria-hidden className="src-tile size-8" data-src={o.tone}>
                      <Icon className="size-[15px]" strokeWidth={2.2} />
                    </span>
                    <span className="min-w-0 flex-1 truncate">{o.label}</span>
                    {o.hint && <span className="hidden shrink-0 text-[12.5px] text-muted min-[420px]:inline">{o.hint}</span>}
                    {on ? (
                      <CornerDownLeft aria-hidden className="size-4 shrink-0 text-accent" />
                    ) : (
                      <ArrowRight aria-hidden className="size-4 shrink-0 text-faint" />
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <div className="pb-safe hidden items-center gap-4 border-t border-line px-4 py-2.5 text-[12px] text-muted [@media(hover:hover)]:flex">
          <span className="flex items-center gap-1.5">
            <span className="kbd">↑</span>
            <span className="kbd">↓</span> move
          </span>
          <span className="flex items-center gap-1.5">
            <span className="kbd">↵</span> run
          </span>
          <span className="flex items-center gap-1.5">
            <span className="kbd">esc</span> close
          </span>
        </div>
      </div>
    </div>
  );
}
