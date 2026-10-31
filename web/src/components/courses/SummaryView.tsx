/** A Circleback summary inside a description: safe Markdown notes, action items, attendees, source link. */
import { CircleCheck, Circle, ExternalLink, Users } from "lucide-react";
import type { Summary } from "@/lib/types";
import { SafeMarkdown, safeUrl } from "./SafeMarkdown";

export const linkBtn =
  "press inline-flex min-h-11 max-w-full items-center gap-1.5 rounded-full border border-[color-mix(in_oklab,var(--accent)_30%,transparent)] bg-accent-soft px-4 text-[13.5px] font-semibold text-accent hover:border-accent hover:shadow-[0_8px_22px_-10px_var(--glow)]";

export function Label({ children }: { children: React.ReactNode }) {
  return <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.1em] text-muted">{children}</p>;
}

export function SummaryView({ summary }: { summary: Summary }) {
  const url = safeUrl(summary.url);
  const people = summary.attendees.map((a) => a.name).filter(Boolean);
  return (
    <div className="space-y-3.5" data-testid="summary-view">
      <Label>
        Lecture summary · {summary.label}
        {summary.duration_min ? ` · ${summary.duration_min} min` : ""}
      </Label>
      {summary.notes_md.trim() && <SafeMarkdown text={summary.notes_md} />}
      {summary.action_items.length > 0 && (
        <div>
          <Label>Action items · {summary.action_items.length}</Label>
          <ul className="space-y-2" data-testid="action-items">
            {summary.action_items.map((a, i) => {
              const done = a.status === "DONE";
              return (
                <li key={i} className="flex items-start gap-2.5">
                  {done ? <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-success" /> : <Circle aria-hidden className="mt-0.5 size-4 shrink-0 text-muted" />}
                  <span className="min-w-0 flex-1 break-words">
                    <span className={done ? "text-muted line-through" : ""}>{a.title}</span>
                    {a.assignee && <span className="text-muted"> · {a.assignee}</span>}
                    {a.description && <span className="mt-0.5 block text-[13px] text-muted">{a.description}</span>}
                  </span>
                  <span
                    className={`shrink-0 rounded-full px-2 py-px text-[11px] font-semibold ${done ? "bg-success-soft text-success" : "bg-accent-soft text-accent"}`}
                  >
                    {done ? "Done" : "Pending"}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {people.length > 0 && (
        <p className="flex items-start gap-2 text-[13px] text-muted">
          <Users aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span className="min-w-0 break-words">{people.join(", ")}</span>
        </p>
      )}
      {url && (
        <a className={linkBtn} href={url} target="_blank" rel="noopener noreferrer">
          Open in Circleback <ExternalLink aria-hidden className="size-3.5" />
        </a>
      )}
    </div>
  );
}
