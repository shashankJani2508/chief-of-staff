"use client";
/**
 * The one command box at the top of every tab. Enter sends POST /api/command with
 * {text, context:{tab, pack_key?}}; the router on the server decides what it means.
 * Ctrl/Cmd+K or "/" focuses it from anywhere. While focused and empty it offers a few example
 * chips (and, on Find, recent searches). Empty states elsewhere can run a command through
 * runCommand(), which fills and submits this box.
 */
import { useEffect, useRef, useState } from "react";
import { ArrowUp, CornerDownLeft, History, Search, X } from "lucide-react";
import { api, errorText, sendCommand } from "@/lib/api";
import type { CommandResult } from "@/lib/types";
import { useCommandContext } from "./CommandContext";
import { ResultView } from "./ResultView";
import { ErrorLine, SkeletonRows } from "./States";

const PLACEHOLDER: Record<string, string> = {
  today: "Ask, find, remind, draft…",
  find: "Find a file, note or answer…",
  revise: "Search this pack or ask…",
  tools: "Ask or open a tool…",
  settings: "Ask anything…",
};

export const SUGGESTIONS: Record<string, string[]> = {
  today: ["what's due this week", "my CV", "revise FSA"],
  find: ["my CV", "what's due this week", "revise FSA"],
  revise: ["revise FSA", "Corporate Finance pack", "what's due this week"],
  tools: ["draft a reply to the placement cell", "my CV", "what's due this week"],
  settings: ["what's due this week", "my CV"],
};

const RUN_EVENT = "cos:run-command";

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

function isEditable(el: Element | null) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el as HTMLElement).isContentEditable;
}

export function CommandBox({ initialResult }: { initialResult?: CommandResult | null }) {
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
      if ((e.metaKey || e.ctrlKey) && k === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      } else if (k === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditable(document.activeElement)) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    const onRun = (e: Event) => runRef.current((e as CustomEvent<string>).detail);
    window.addEventListener("keydown", onKey);
    window.addEventListener(RUN_EVENT, onRun);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(RUN_EVENT, onRun);
    };
  }, []);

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
    <div className="space-y-2">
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
        <label htmlFor="command-box" className="sr-only">
          Command
        </label>
        <Search aria-hidden className="pointer-events-none absolute left-4 top-1/2 size-[18px] -translate-y-1/2 text-muted" />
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
          className="block h-[52px] w-full rounded-[var(--radius-lg)] border border-line bg-raised pl-11 pr-14 text-[16px] min-[480px]:[@media(hover:hover)]:pr-32 text-text shadow-[var(--shadow-1)] transition-[border-color,box-shadow] duration-[var(--dur-fast)] placeholder:text-muted hover:border-line-strong focus:border-accent focus:shadow-[var(--shadow-focus)] focus:outline-none"
        />
        <span id="command-hint" className="sr-only">
          Press Enter to send. Control K or slash focuses this box from anywhere.
        </span>
        {!hasText && (
          <span aria-hidden className="pointer-events-none absolute right-14 top-1/2 hidden -translate-y-1/2 items-center gap-1 min-[480px]:[@media(hover:hover)]:flex">
            <span className="kbd">{mac ? "⌘" : "Ctrl"}</span>
            <span className="kbd">K</span>
          </span>
        )}
        <button
          type="submit"
          aria-label="Send"
          disabled={!hasText || loading}
          className="group absolute right-1 top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-full"
        >
          <span
            className={`flex size-8 items-center justify-center rounded-full transition-[background-color,color,transform] duration-[var(--dur-base)] ${hasText ? "bg-accent text-accent-contrast group-active:scale-95" : "bg-sunken text-faint"}`}
          >
            <ArrowUp aria-hidden className="size-[17px]" strokeWidth={2.4} />
          </span>
        </button>

        {showPanel && (
          <div
            data-testid="command-suggestions"
            className="animate-rise absolute inset-x-0 top-[calc(100%+6px)] z-30 overflow-hidden rounded-[var(--radius-lg)] border border-line bg-raised shadow-[var(--shadow-2)]"
          >
            <p className="px-4 pt-3 text-[11.5px] font-medium uppercase tracking-[0.08em] text-muted">Try</p>
            <ul aria-label="Suggestions" className="flex flex-wrap gap-2 px-3 pb-3 pt-2">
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
                <p className="border-t border-line px-4 pt-3 text-[11.5px] font-medium uppercase tracking-[0.08em] text-muted">Recent</p>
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

      <div aria-live="polite" data-testid="command-result">
        {loading && (
          <div className="panel px-1 py-1">
            <SkeletonRows count={3} />
          </div>
        )}
        {error && (
          <div className="panel">
            <ErrorLine text={error} onRetry={() => void run(lastText.current)} />
          </div>
        )}
        {result && !loading && (
          <div className="panel animate-rise relative overflow-hidden">
            {FRAMED_LABEL[result.type] ? (
              <div className="flex min-h-12 items-center justify-between border-b border-line pl-4">
                <p className="text-[12px] font-semibold uppercase tracking-[0.09em] text-muted">{FRAMED_LABEL[result.type]!(result)}</p>
                {clearBtn}
              </div>
            ) : (
              <div className="absolute right-0 top-0 z-10">{clearBtn}</div>
            )}
            <div className={FRAMED_LABEL[result.type] ? "" : "pr-11"}>
              <ResultView result={result} onResult={setResult} onClear={() => setResult(null)} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
