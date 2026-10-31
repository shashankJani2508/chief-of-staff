"use client";
/**
 * The one command box at the top of every tab. Enter sends POST /api/command with
 * {text, context:{tab, pack_key?}}; the router on the server decides what it means.
 * "/" focuses it from anywhere (Ctrl/Cmd+K opens the full command palette, see CommandPalette).
 * While focused and empty it offers a few example chips (and, on Find, recent searches). Empty
 * states, the palette and quick actions run a command through runCommand(), which fills and
 * submits this box, or fillCommand(), which only pre-fills it and focuses it.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowUp, CornerDownLeft, History, Search, Sparkles, X } from "lucide-react";
import { api, errorText, sendCommand } from "@/lib/api";
import type { CommandResult, ItemOut } from "@/lib/types";
import { useCommandContext } from "./CommandContext";
import { ResultView } from "./ResultView";
import { ErrorLine, SkeletonRows } from "./States";

const PLACEHOLDER: Record<string, string> = {
  today: "Ask, find, remind, draft…",
  courses: "Ask about a lecture or course…",
  find: "Find a file, note or answer…",
  revise: "Search this pack or ask…",
  tools: "Ask or open a tool…",
  settings: "Ask anything…",
};

export const SUGGESTIONS: Record<string, string[]> = {
  today: ["what's due this week", "my CV", "revise FSA"],
  courses: ["what's next in my courses", "summary of my last lecture", "what's due this week"],
  find: ["my CV", "what's due this week", "revise FSA"],
  revise: ["revise FSA", "Corporate Finance pack", "what's due this week"],
  tools: ["draft a reply to the placement cell", "my CV", "what's due this week"],
  settings: ["what's due this week", "my CV"],
};

const RUN_EVENT = "cos:run-command";
const FILL_EVENT = "cos:fill-command";
export const PALETTE_EVENT = "cos:open-palette";

/** Result types shown under a small header bar (label + clear). Others keep the bare line. */
const FRAMED_LABEL: Partial<Record<CommandResult["type"], (r: CommandResult) => string>> = {
  items: (r) => {
    const n = r.type === "items" ? r.items.length : 0;
    return n === 0 ? "Results" : n === 1 ? "1 result" : `${n} results`;
  },
  proposal: () => "Calendar preview",
};

/** Fill the command box with `text` and submit it (used by empty-state chips). */
export function runCommand(text: string) {
  window.dispatchEvent(new CustomEvent<string>(RUN_EVENT, { detail: text }));
}

/** Put `text` in the command box and focus it, without sending (quick actions like "Add task"). */
export function fillCommand(text: string) {
  window.dispatchEvent(new CustomEvent<string>(FILL_EVENT, { detail: text }));
}

/** Open the full-screen command palette. */
export function openPalette() {
  window.dispatchEvent(new Event(PALETTE_EVENT));
}

function isEditable(el: Element | null) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el as HTMLElement).isContentEditable;
}

interface BoxProps {
  initialResult?: CommandResult | null;
  /** Client-side filter applied to "items" results (Find's type tabs). */
  itemFilter?: (item: ItemOut) => boolean;
  /** Told whenever the shown result changes (Find uses it to count result types). */
  onResultChange?: (r: CommandResult | null) => void;
  /** Rendered just above a shown result (Find's type tabs). */
  aboveResult?: ReactNode;
}

export function CommandBox({ initialResult, itemFilter, onResultChange, aboveResult }: BoxProps) {
  const ctx = useCommandContext();
  const [text, setText] = useState("");
  const [result, setResult] = useState<CommandResult | null>(initialResult ?? null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recent, setRecent] = useState<string[]>([]);
  const [focused, setFocused] = useState(false);
  const [mac, setMac] = useState(false);
  const lastText = useRef("");
  const busy = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const runRef = useRef<(v: string) => void>(() => {});

  async function run(value: string) {
    const v = value.trim();
    if (!v || busy.current) return; // empty input and duplicate submissions are ignored
    busy.current = true;
    lastText.current = v;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await sendCommand(v, ctx));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
      busy.current = false;
    }
  }

  useEffect(() => {
    runRef.current = (v: string) => {
      setText(v);
      setFocused(false);
      void run(v);
    };
  });

  useEffect(() => {
    queueMicrotask(() => setMac(/Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent)));
    const onKey = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if (k === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditable(document.activeElement)) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    const onRun = (e: Event) => runRef.current((e as CustomEvent<string>).detail);
    const onFill = (e: Event) => {
      const v = (e as CustomEvent<string>).detail;
      setText(v);
      requestAnimationFrame(() => {
        const el = inputRef.current;
        if (!el) return;
        el.focus();
        el.setSelectionRange(v.length, v.length);
      });
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(RUN_EVENT, onRun);
    window.addEventListener(FILL_EVENT, onFill);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(RUN_EVENT, onRun);
      window.removeEventListener(FILL_EVENT, onFill);
    };
  }, []);

  const reportRef = useRef(onResultChange);
  useEffect(() => {
    reportRef.current = onResultChange;
  });
  useEffect(() => {
    reportRef.current?.(loading ? null : result);
  }, [result, loading]);

  async function loadRecent() {
    if (ctx.tab !== "find") return;
    try {
      setRecent((await api.get<string[]>("/api/find/recent")).slice(0, 5));
    } catch {
      setRecent([]);
    }
  }

  const suggestions = SUGGESTIONS[ctx.tab] ?? SUGGESTIONS.today;
  const clearBtn = (
    <button
      type="button"
      aria-label="Clear result"
      onClick={() => {
        setResult(null);
        inputRef.current?.focus();
      }}
      className="flex size-12 items-center justify-center rounded-full text-muted hover:text-text"
    >
      <X aria-hidden className="size-4" />
    </button>
  );
  const showRecent = ctx.tab === "find" && recent.length > 0;
  const showPanel = focused && text === "" && !loading;
  const hasText = text.trim().length > 0;

  return (
    <div className="space-y-3">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          setFocused(false);
          void run(text);
        }}
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocused(false);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            if (text) setText("");
            else setFocused(false);
          }
        }}
        className="relative"
      >
        <div className="orb" data-loading={loading || undefined}>
          <label htmlFor="command-box" className="sr-only">
            Command
          </label>
          <span aria-hidden className="pointer-events-none absolute left-3 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-[10px] bg-grad text-white shadow-[0_6px_16px_-6px_var(--glow)]">
            {loading ? <Sparkles className="size-[16px] animate-pulse" /> : <Search className="size-[16px]" strokeWidth={2.4} />}
          </span>
          <input
            ref={inputRef}
            id="command-box"
            data-testid="command-box"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onFocus={() => {
              setFocused(true);
              void loadRecent();
            }}
            onClick={() => setFocused(true)}
            placeholder={PLACEHOLDER[ctx.tab] ?? PLACEHOLDER.today}
            autoComplete="off"
            enterKeyHint="send"
            aria-describedby="command-hint"
            className="relative block h-[56px] w-full rounded-[var(--radius-lg)] bg-transparent pl-14 pr-14 text-[16px] text-text placeholder:text-muted focus:outline-none min-[480px]:[@media(hover:hover)]:pr-36"
          />
          <span id="command-hint" className="sr-only">
            Press Enter to send. Slash focuses this box; Control K opens the command palette.
          </span>
          {!hasText && (
            <button
              type="button"
              tabIndex={-1}
              aria-label="Open command palette"
              onMouseDown={(e) => e.preventDefault()}
              onClick={openPalette}
              className="absolute right-14 top-1/2 hidden h-11 -translate-y-1/2 items-center gap-1 rounded-full px-1.5 min-[480px]:[@media(hover:hover)]:flex"
            >
              <span className="kbd">{mac ? "⌘" : "Ctrl"}</span>
              <span className="kbd">K</span>
            </button>
          )}
          <button
            type="submit"
            aria-label="Send"
            disabled={!hasText || loading}
            className="group absolute right-1.5 top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-full focus-visible:outline-offset-[-2px]"
          >
            <span
              className={`flex size-9 items-center justify-center rounded-full transition-[background-color,color,transform,box-shadow] duration-[var(--dur-base)] ${hasText ? "bg-grad-strong text-white shadow-[0_8px_20px_-6px_var(--glow)] group-hover:scale-105 group-active:scale-90" : "bg-sunken text-faint"}`}
            >
              <ArrowUp aria-hidden className="size-[18px]" strokeWidth={2.5} />
            </span>
          </button>
        </div>

        {showPanel && (
          <div
            data-testid="command-suggestions"
            className="glass-pop animate-rise absolute inset-x-0 top-[calc(100%+8px)] z-30 overflow-hidden rounded-[var(--radius-lg)]"
          >
            <p className="flex items-center gap-1.5 px-4 pt-3.5 text-[11.5px] font-semibold uppercase tracking-[0.1em] text-muted">
              <Sparkles aria-hidden className="size-3.5 text-accent" /> Try
            </p>
            <ul aria-label="Suggestions" className="flex flex-wrap gap-2 px-3 pb-3.5 pt-2.5">
              {suggestions.map((s) => (
                <li key={s}>
                  <button type="button" className="chip" onMouseDown={(e) => e.preventDefault()} onClick={() => runRef.current(s)}>
                    {s}
                  </button>
                </li>
              ))}
            </ul>
            {showRecent && (
              <>
                <p className="border-t border-line px-4 pt-3 text-[11.5px] font-semibold uppercase tracking-[0.1em] text-muted">Recent</p>
                <ul aria-label="Recent searches" className="pb-1.5 pt-1">
                  {recent.map((r) => (
                    <li key={r}>
                      <button
                        type="button"
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => runRef.current(r)}
                        className="row-hit group/r flex min-h-11 w-full items-center gap-3 px-4 text-left text-sm"
                      >
                        <History aria-hidden className="size-4 shrink-0 text-muted" />
                        <span className="min-w-0 flex-1 truncate">{r}</span>
                        <CornerDownLeft aria-hidden className="size-3.5 shrink-0 text-faint opacity-0 group-hover/r:opacity-100" />
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </form>

      {result && !loading && aboveResult}
      <div aria-live="polite" data-testid="command-result">
        {loading && (
          <div className="panel overflow-clip px-1 py-1">
            <SkeletonRows count={3} />
          </div>
        )}
        {error && (
          <div className="panel overflow-clip">
            <ErrorLine text={error} onRetry={() => void run(lastText.current)} />
          </div>
        )}
        {result && !loading && (
          <div className={`${result.type === "answer" ? "card-glow" : "panel"} animate-rise relative overflow-clip`}>
            {FRAMED_LABEL[result.type] ? (
              <div className="flex min-h-12 items-center justify-between border-b border-line pl-4">
                <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-muted">{FRAMED_LABEL[result.type]!(result)}</p>
                {clearBtn}
              </div>
            ) : (
              <div className="absolute right-0 top-0 z-10">{clearBtn}</div>
            )}
            <div className={FRAMED_LABEL[result.type] ? "" : "pr-11"}>
              <ResultView result={result} onResult={setResult} onClear={() => setResult(null)} itemFilter={itemFilter} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
