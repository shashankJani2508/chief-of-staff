"use client";
/**
 * The closed-by-default description of a lecture row. Only non-empty groups, in this order:
 * Pre-reads, Slides, Post-reads, Resources (Other last), Recording, Lecture summary, then My notes.
 */
import { ExternalLink, PlayCircle, Paperclip } from "lucide-react";
import type { Lecture } from "@/lib/types";
import { ItemList } from "../ItemList";
import { MyNotes } from "./MyNotes";
import { safeUrl } from "./SafeMarkdown";
import { Label, SummaryView, linkBtn } from "./SummaryView";

export const BODY_CLASS = "space-y-4 pb-4 pl-4 pr-4 pt-1 min-[360px]:pl-[56px] text-[14px]";

const GROUP_ORDER = ["Pre-reads", "Slides", "Post-reads", "Resources", "Other"];
const rank = (t: string) => {
  const i = GROUP_ORDER.indexOf(t.replace(/\s*\(\d+\)$/, ""));
  return i < 0 ? GROUP_ORDER.length : i;
};

export function LectureBody({ lecture: l }: { lecture: Lecture }) {
  const meeting = safeUrl(l.meeting_link);
  const rec = l.recording ? safeUrl(l.recording.url) : null;
  const files = (l.attachments ?? []).map((a) => ({ ...a, url: safeUrl(a.url) })).filter((a) => a.url);
  const groups = [...(l.groups ?? [])].filter((g) => g.items.length > 0).sort((a, b) => rank(a.title) - rank(b.title));
  return (
    <div className={BODY_CLASS} data-testid="lecture-body">
      <dl className="grid grid-cols-1 gap-y-0.5 min-[440px]:grid-cols-[minmax(4.5rem,max-content)_minmax(0,1fr)] min-[440px]:gap-x-5 min-[440px]:gap-y-2">
        <dt className="text-[12.5px] text-muted min-[440px]:pt-px">When</dt>
        <dd className="min-w-0 break-words">{l.label}</dd>
        {l.room && (
          <>
            <dt className="pt-2 text-[12.5px] text-muted min-[440px]:pt-px">Room</dt>
            <dd className="min-w-0 break-words">{l.room}</dd>
          </>
        )}
        {l.attendance_required && (
          <>
            <dt className="pt-2 text-[12.5px] text-muted min-[440px]:pt-px">Attendance</dt>
            <dd>Required</dd>
          </>
        )}
      </dl>
      {(meeting || files.length > 0) && (
        <ul className="flex flex-wrap gap-2">
          {meeting && (
            <li className="max-w-full">
              <a className={linkBtn} href={meeting} target="_blank" rel="noopener noreferrer">
                Join meeting <ExternalLink aria-hidden className="size-3.5" />
              </a>
            </li>
          )}
          {files.map((a, i) => (
            <li key={i} className="max-w-full">
              <a className={linkBtn} href={a.url!} target="_blank" rel="noopener noreferrer">
                <Paperclip aria-hidden className="size-3.5 shrink-0" />
                <span className="truncate">{a.title}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
      {l.notes && (
        <div>
          <Label>Session notes (Nexus)</Label>
          <p className="whitespace-pre-wrap break-words leading-relaxed">{l.notes}</p>
        </div>
      )}
      {groups.map((g) => {
        const title = g.title.replace(/\s*\(\d+\)$/, "");
        return (
          <div key={g.key} className="-ml-1 -mr-3" data-testid="lecture-group" data-group={title}>
            <p className="mb-1 pl-1 text-[11px] font-semibold uppercase tracking-[0.1em] text-muted">
              {title} · {g.items.length}
            </p>
            <ItemList items={g.items} label={title} />
          </div>
        );
      })}
      {rec && l.recording && (
        <div data-testid="lecture-recording">
          <Label>Recording</Label>
          <a className={linkBtn} href={rec} target="_blank" rel="noopener noreferrer">
            <PlayCircle aria-hidden className="size-4 shrink-0" />
            <span className="truncate">{l.recording.title}</span>
          </a>
        </div>
      )}
      {l.summary && <SummaryView summary={l.summary} />}
      <MyNotes lectureId={l.id} initial={l.my_notes ?? []} />
    </div>
  );
}
