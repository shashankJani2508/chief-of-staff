"use client";
/**
 * The hidden detail panel of an item: fields, verbatim quotes with their source, links, tags,
 * change history, a note and action buttons. Actions run here and render their result inline.
 */
import { useState } from "react";
import { ExternalLink, FlaskConical, Laptop } from "lucide-react";
import { api, asResult, errorText, sendCommand } from "@/lib/api";
import type { CommandResult, ItemAction, ItemOut } from "@/lib/types";
import { sourceOf } from "@/lib/ui";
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

const linkBtn =
  "inline-flex min-h-11 max-w-full items-center gap-1.5 rounded-full border border-line bg-raised px-3.5 text-[13.5px] font-medium text-accent transition-colors duration-[var(--dur-fast)] hover:border-accent hover:bg-accent-soft";
const actionBtn =
  "inline-flex min-h-11 items-center rounded-full border border-line-strong bg-raised px-4 text-[13.5px] font-medium text-text transition-colors duration-[var(--dur-fast)] hover:border-accent hover:text-accent disabled:opacity-60";

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <p className="mb-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-muted">{children}</p>;
}

export function ItemDescription({ item }: { item: ItemOut }) {
  const d = item.description ?? {};
  const ctx = useCommandContext();
  const [result, setResult] = useState<CommandResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const src = sourceOf(item);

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

  const note = d.note && !(item.fixture && /fixture/i.test(d.note)) ? d.note : null;
  // Drop a duplicated history line (same text + same minute) so the timeline stays honest and short.
  const history = (d.history ?? []).filter(
    (h, i, all) => all.findIndex((o) => o.text === h.text && fmtIst(o.at) === fmtIst(h.at)) === i,
  );

  return (
    <div className="space-y-4 pb-4 pl-4 pr-4 pt-1 min-[360px]:pl-[56px] text-[14px]" data-testid="item-description">
      {d.fields && d.fields.length > 0 && (
        <dl className="grid grid-cols-1 gap-y-0.5 min-[440px]:grid-cols-[minmax(4.5rem,max-content)_minmax(0,1fr)] min-[440px]:gap-x-5 min-[440px]:gap-y-2">
          {d.fields.map((f, i) => (
            <div key={i} className="contents">
              <dt className={`text-[12.5px] text-muted min-[440px]:pt-px ${i === 0 ? "" : "pt-2"}`}>{f.label}</dt>
              <dd className="min-w-0 break-words">
                {/^source$/i.test(f.label) && src !== "none" ? (
                  <span className="inline-flex items-center gap-2">
                    <span aria-hidden className="src-dot" data-src={src} />
                    {f.value}
                  </span>
                ) : (
                  f.value
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {d.quotes && d.quotes.length > 0 && (
        <div>
          <SectionLabel>{d.quotes.length === 1 ? "Source" : `Sources · ${d.quotes.length}`}</SectionLabel>
          <ul className="space-y-3">
            {d.quotes.map((q, i) => (
              <li key={i}>
                <blockquote className="rounded-r-[var(--radius-sm)] border-l-[3px] border-accent bg-sunken/70 py-2.5 pl-3.5 pr-3 font-display text-[17px] italic leading-snug break-words">
                  “{q.text}”
                </blockquote>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted">
                  <span className="min-w-0 break-words">
                    <span className="font-medium text-text">{q.doc_title}</span> · {q.location}
                  </span>
                  {q.laptop_only ? (
                    <span className="inline-flex min-h-11 items-center gap-1.5">
                      <Laptop aria-hidden className="size-3.5" /> On your laptop
                    </span>
                  ) : q.link ? (
                    <a className={linkBtn} href={q.link} target="_blank" rel="noopener noreferrer">
                      Open <ExternalLink aria-hidden className="size-3.5" />
                    </a>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {d.links && d.links.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {d.links.map((l, i) => (
            <li key={i} className="max-w-full">
              {l.url ? (
                <a className={linkBtn} href={l.url} target="_blank" rel="noopener noreferrer">
                  <span className="truncate">{l.label}</span> <ExternalLink aria-hidden className="size-3.5 shrink-0" />
                </a>
              ) : l.laptop_path ? (
                <span className="inline-flex min-h-11 items-center gap-1.5 break-all text-[13px] text-muted">
                  <Laptop aria-hidden className="size-3.5 shrink-0" /> On your laptop: {l.laptop_path}
                </span>
              ) : (
                <span className="text-muted">{l.label}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      {d.tags && d.tags.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Tags">
          {d.tags.map((t) => (
            <li key={t} className="rounded-full bg-sunken px-2.5 py-0.5 text-[12.5px] text-muted">
              #{t}
            </li>
          ))}
        </ul>
      )}

      {history.length > 0 && (
        <div>
          <SectionLabel>History</SectionLabel>
          <ol className="relative space-y-1.5 border-l border-line pl-4 text-[13px] text-muted">
            {history.map((h, i) => (
              <li key={i} className="relative">
                <span aria-hidden className="absolute -left-[20.5px] top-[7px] size-[7px] rounded-full border border-line-strong bg-raised" />
                <span className="tabular text-text">{fmtIst(h.at)}</span> · {h.text}
              </li>
            ))}
          </ol>
        </div>
      )}

      {(note || item.fixture) && (
        <div className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
          {item.fixture && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-line-strong px-2.5 py-0.5 text-[12px]">
              <FlaskConical aria-hidden className="size-3.5" /> Fixture data · development only
            </span>
          )}
          {note && <span>{note}</span>}
        </div>
      )}

      {d.actions && d.actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {d.actions.map((a, i) =>
            a.href ? (
              <a key={i} href={a.href} target="_blank" rel="noopener noreferrer" className={actionBtn}>
                {a.label}
              </a>
            ) : (
              <button key={i} type="button" disabled={busy !== null} onClick={() => run(a)} className={actionBtn}>
                {busy === a.label ? "Working…" : a.label}
              </button>
            ),
          )}
        </div>
      )}
      {error && <p className="text-danger">{error}</p>}
      {result && (
        <div className="rounded-[var(--radius-md)] border border-line">
          <ResultView result={result} onClear={() => setResult(null)} />
        </div>
      )}
    </div>
  );
}
