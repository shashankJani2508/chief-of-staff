"use client";
/**
 * The hidden detail panel of an item: fields, verbatim quotes with their source, links, tags,
 * change history, a note and action buttons. Actions run here and render their result inline.
 */
import { useState } from "react";
import { ExternalLink, Laptop } from "lucide-react";
import { api, asResult, errorText, sendCommand } from "@/lib/api";
import type { CommandResult, ItemAction, ItemOut } from "@/lib/types";
import { useCommandContext } from "./CommandContext";
import { ResultView } from "./ResultView";

const IST_FMT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

export function fmtIst(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : IST_FMT.format(d);
}

export function ItemDescription({ item }: { item: ItemOut }) {
  const d = item.description ?? {};
  const ctx = useCommandContext();
  const [result, setResult] = useState<CommandResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(a: ItemAction) {
    setBusy(a.label);
    setError(null);
    try {
      if (a.command) setResult(await sendCommand(a.command, ctx));
      else if (a.post) setResult(asResult(await api.post<unknown>(a.post), "Done."));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const note = [d.note, item.fixture ? "Fixture data (development only)" : null].filter(Boolean).join(" · ");

  return (
    <div className="space-y-3 border-l-2 border-line py-2 pl-4 pr-3 ml-[21px] mb-2 text-sm" data-testid="item-description">
      {d.fields && d.fields.length > 0 && (
        <dl className="grid grid-cols-[minmax(4.5rem,auto)_1fr] gap-x-4 gap-y-1">
          {d.fields.map((f, i) => (
            <div key={i} className="contents">
              <dt className="text-muted">{f.label}</dt>
              <dd className="min-w-0 break-words">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}

      {d.quotes && d.quotes.length > 0 && (
        <ul className="space-y-2">
          {d.quotes.map((q, i) => (
            <li key={i}>
              <blockquote className="border-l-2 border-accent pl-3 italic break-words">“{q.text}”</blockquote>
              <div className="mt-1 flex flex-wrap items-center gap-x-2 text-[13px] text-muted">
                <span className="break-words">
                  {q.doc_title} · {q.location}
                </span>
                {q.laptop_only ? (
                  <span className="inline-flex items-center gap-1">
                    <Laptop aria-hidden className="size-3.5" /> On your laptop
                  </span>
                ) : q.link ? (
                  <a className="inline-flex min-h-11 items-center gap-1 text-accent hover:underline" href={q.link} target="_blank" rel="noopener noreferrer">
                    Open <ExternalLink aria-hidden className="size-3.5" />
                  </a>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      {d.links && d.links.length > 0 && (
        <ul className="flex flex-wrap gap-x-4">
          {d.links.map((l, i) => (
            <li key={i}>
              {l.url ? (
                <a className="inline-flex min-h-11 items-center gap-1 text-accent hover:underline" href={l.url} target="_blank" rel="noopener noreferrer">
                  {l.label} <ExternalLink aria-hidden className="size-3.5" />
                </a>
              ) : l.laptop_path ? (
                <span className="inline-flex min-h-11 items-center gap-1 text-muted break-all">
                  <Laptop aria-hidden className="size-3.5 shrink-0" /> On your laptop: {l.laptop_path}
                </span>
              ) : (
                <span className="text-muted">{l.label}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      {d.tags && d.tags.length > 0 && <p className="text-[13px] text-muted">{d.tags.map((t) => `#${t}`).join("  ")}</p>}

      {d.history && d.history.length > 0 && (
        <ul className="space-y-0.5 text-[13px] text-muted">
          {d.history.map((h, i) => (
            <li key={i}>
              <span className="tabular">{fmtIst(h.at)}</span> · {h.text}
            </li>
          ))}
        </ul>
      )}

      {note && <p className="text-[13px] text-muted">{note}</p>}

      {d.actions && d.actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {d.actions.map((a, i) =>
            a.href ? (
              <a
                key={i}
                href={a.href}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center rounded-[var(--radius-sm)] border border-line px-3 hover:bg-sunken"
              >
                {a.label}
              </a>
            ) : (
              <button
                key={i}
                type="button"
                disabled={busy !== null}
                onClick={() => run(a)}
                className="inline-flex min-h-11 items-center rounded-[var(--radius-sm)] border border-line px-3 hover:bg-sunken disabled:opacity-60"
              >
                {busy === a.label ? "Working…" : a.label}
              </button>
            ),
          )}
        </div>
      )}
      {error && <p className="text-danger">{error}</p>}
      {result && <ResultView result={result} onClear={() => setResult(null)} />}
    </div>
  );
}
