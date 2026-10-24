"use client";
/**
 * The one command box at the top of every tab. Enter sends POST /api/command with
 * {text, context:{tab, pack_key?}}; the router on the server decides what it means.
 * On Find, recent searches show only while the box is focused and empty.
 */
import { useRef, useState } from "react";
import { ArrowUp, Search, X } from "lucide-react";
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

export function CommandBox({ initialResult }: { initialResult?: CommandResult | null }) {
  const ctx = useCommandContext();
  const [text, setText] = useState("");
  const [result, setResult] = useState<CommandResult | null>(initialResult ?? null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recent, setRecent] = useState<string[]>([]);
  const [focused, setFocused] = useState(false);
  const lastText = useRef("");
  const inputRef = useRef<HTMLInputElement>(null);

  async function run(value: string) {
    const v = value.trim();
    if (!v) return;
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
    }
  }

  async function loadRecent() {
    if (ctx.tab !== "find") return;
    try {
      setRecent((await api.get<string[]>("/api/find/recent")).slice(0, 5));
    } catch {
      setRecent([]);
    }
  }

  const showRecent = ctx.tab === "find" && focused && text === "" && recent.length > 0;

  return (
    <div className="space-y-1">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          void run(text);
        }}
        className="relative"
      >
        <label htmlFor="command-box" className="sr-only">
          Command
        </label>
        <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-[18px] -translate-y-1/2 text-muted" />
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
          onBlur={() => setTimeout(() => setFocused(false), 150)}
          placeholder={PLACEHOLDER[ctx.tab] ?? PLACEHOLDER.today}
          autoComplete="off"
          enterKeyHint="send"
          className="block h-12 w-full rounded-[var(--radius-md)] border border-line bg-raised pl-10 pr-12 text-[16px] text-text shadow-[var(--shadow-1)] placeholder:text-muted focus:border-accent focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-focus"
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={!text.trim() || loading}
          className="absolute right-0.5 top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-[var(--radius-sm)] text-accent disabled:text-muted"
        >
          <ArrowUp aria-hidden className="size-5" />
        </button>
        {showRecent && (
          <ul
            aria-label="Recent searches"
            className="animate-rise absolute inset-x-0 top-[calc(100%+4px)] z-30 rounded-[var(--radius-md)] border border-line bg-raised py-1 shadow-[var(--shadow-2)]"
          >
            {recent.map((r) => (
              <li key={r}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    setText(r);
                    void run(r);
                  }}
                  className="flex min-h-11 w-full items-center gap-3 truncate px-3 text-left text-sm hover:bg-sunken"
                >
                  <Search aria-hidden className="size-4 shrink-0 text-muted" />
                  <span className="truncate">{r}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </form>

      <div aria-live="polite" data-testid="command-result">
        {loading && <SkeletonRows count={3} />}
        {error && <ErrorLine text={error} onRetry={() => void run(lastText.current)} />}
        {result && !loading && (
          <div className="animate-rise relative rounded-[var(--radius-md)] border border-line bg-surface">
            <button
              type="button"
              aria-label="Clear result"
              onClick={() => {
                setResult(null);
                inputRef.current?.focus();
              }}
              className="absolute right-0 top-0 z-10 flex size-11 items-center justify-center text-muted hover:text-text"
            >
              <X aria-hidden className="size-4" />
            </button>
            <div className="pr-10">
              <ResultView result={result} onResult={setResult} onClear={() => setResult(null)} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
