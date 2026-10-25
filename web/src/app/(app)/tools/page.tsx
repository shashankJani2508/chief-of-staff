"use client";
/**
 * Tools: an app-launcher grid. Quick actions pre-fill or run the command box (nothing acts outside
 * the app without a tap: drafts stay drafts, calendar blocks still need Confirm). "Your tools" are
 * one-tap links (GET /api/tools) that open in a new tab; delete = trash on hover (laptop) or touch
 * and hold to edit (phone), both with Undo. Recent drafts (GET /api/drafts) open the draft sheet.
 */
import { useEffect, useRef, useState } from "react";
import { CalendarPlus, CalendarRange, CircleCheck, PenLine, Trash2, type LucideIcon } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { DraftResult, ItemOut } from "@/lib/types";
import { letterOf, tileTone } from "@/lib/ui";
import { CommandBox, fillCommand, runCommand } from "@/components/CommandBox";
import { linkOf, useDismissable } from "@/components/ItemList";
import { ItemTile } from "@/components/ItemRow";
import { DraftSheet } from "@/components/ResultView";
import { EmptyState, ErrorLine, PageHeader, Panel, SectionHeading } from "@/components/States";

const QUICK: { label: string; icon: LucideIcon; src: string; run: () => void }[] = [
  { label: "Draft email", icon: PenLine, src: "gmail", run: () => fillCommand("draft a reply to ") },
  { label: "Block time", icon: CalendarPlus, src: "calendar", run: () => fillCommand("block ") },
  { label: "Add task", icon: CircleCheck, src: "granola", run: () => fillCommand("remind me to ") },
  { label: "Due this week", icon: CalendarRange, src: "nexus", run: () => runCommand("what's due this week") },
];

const tileLabel = "line-clamp-2 w-full text-center text-[12.5px] font-medium leading-tight";

function ToolGrid({ tools }: { tools: ItemOut[] }) {
  const { items, remove } = useDismissable(tools);
  const [editing, setEditing] = useState(false);
  const hold = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelHold = () => {
    if (hold.current) clearTimeout(hold.current);
    hold.current = null;
  };

  if (items.length === 0) return <EmptyState text="No tools configured yet." chip="what's due this week" onChip={() => runCommand("what's due this week")} />;
  return (
    <>
      <ul aria-label="Tools" className="stagger grid grid-cols-3 gap-x-2 gap-y-5 px-2 py-5 min-[480px]:grid-cols-4 lg:grid-cols-5">
        {items.map((t, i) => {
          const href = linkOf(t);
          const canDelete = Boolean(t.dismiss_url);
          return (
            <li key={t.id} className="app-tile group relative flex min-w-0 flex-col items-center" data-editing={editing || undefined} data-item-id={t.id} style={{ "--i": i } as React.CSSProperties}>
              <a
                href={href ?? undefined}
                target="_blank"
                rel="noopener noreferrer"
                aria-disabled={!href || undefined}
                onClick={(e) => {
                  if (editing || !href) e.preventDefault();
                }}
                onPointerDown={(e) => {
                  if (e.pointerType === "mouse" || !canDelete) return;
                  cancelHold();
                  hold.current = setTimeout(() => setEditing(true), 550);
                }}
                onPointerUp={cancelHold}
                onPointerLeave={cancelHold}
                onPointerCancel={cancelHold}
                onContextMenu={(e) => {
                  if (canDelete && e.nativeEvent instanceof PointerEvent && e.nativeEvent.pointerType !== "mouse") e.preventDefault();
                }}
                className="flex min-h-11 w-full flex-col items-center gap-2 rounded-[18px] px-1 py-1.5 [-webkit-touch-callout:none]"
              >
                <span aria-hidden className="app-icon font-display text-[26px] font-bold" data-src-card={tileTone(t.title)}>
                  {letterOf(t.title)}
                </span>
                <span className={tileLabel}>{t.title}</span>
              </a>
              {canDelete && (
                <button
                  type="button"
                  aria-label={`Delete ${t.title}`}
                  onClick={() => void remove(t)}
                  className={`absolute -top-1 right-1 z-[2] flex size-11 items-center justify-center rounded-full transition-opacity duration-[var(--dur-fast)] focus-visible:opacity-100 ${editing ? "opacity-100" : "pointer-events-none opacity-0 group-hover:pointer-events-auto group-hover:opacity-100 group-has-[:focus-visible]:pointer-events-auto group-has-[:focus-visible]:opacity-100 focus-visible:pointer-events-auto"}`}
                >
                  <span className="flex size-7 items-center justify-center rounded-full bg-[#e11d48] text-white shadow-[0_6px_16px_-4px_rgb(225_29_72/0.7)]">
                    <Trash2 aria-hidden className="size-3.5" />
                  </span>
                </button>
              )}
            </li>
          );
        })}
      </ul>
      {editing ? (
        <div className="flex justify-center pb-4">
          <button type="button" className="btn btn-primary" onClick={() => setEditing(false)}>
            Done
          </button>
        </div>
      ) : (
        items.some((t) => t.dismiss_url) && <p className="hidden px-4 pb-4 text-center text-[12.5px] text-muted [@media(hover:none)]:block">Touch and hold a tool to remove it.</p>
      )}
    </>
  );
}

export default function ToolsPage() {
  const [tools, setTools] = useState<ItemOut[] | null>(null);
  const [drafts, setDrafts] = useState<ItemOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<DraftResult | null>(null);

  async function load() {
    setError(null);
    try {
      const [t, d] = await Promise.all([api.get<ItemOut[]>("/api/tools"), api.get<ItemOut[]>("/api/drafts").catch(() => [])]);
      setTools(Array.isArray(t) ? t : []);
      setDrafts(Array.isArray(d) ? d : []);
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void load());
  }, []);

  return (
    <>
      <div className="sticky-glass sticky top-0 z-20 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader title="Tools" eyebrow="Launcher" context={tools && tools.length > 0 ? <span>Each tool opens in a new tab.</span> : null} />

      <section aria-label="Quick actions">
        <SectionHeading>Quick actions</SectionHeading>
        <ul className="stagger grid grid-cols-2 gap-3 min-[560px]:grid-cols-4">
          {QUICK.map((q, i) => {
            const Icon = q.icon;
            return (
              <li key={q.label} style={{ "--i": i } as React.CSSProperties}>
                <button
                  type="button"
                  onClick={q.run}
                  data-src-card={q.src}
                  className="course-card group flex min-h-[96px] w-full flex-col items-start justify-between gap-3 p-3.5 text-left"
                >
                  <span aria-hidden className="src-tile size-10 rounded-[13px]" data-src={q.src}>
                    <Icon className="size-[18px]" />
                  </span>
                  <span className="font-display text-[15.5px] font-semibold leading-tight tracking-[-0.01em]">{q.label}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      {error && (
        <Panel className="mt-6">
          <ErrorLine text={error} onRetry={() => void load()} />
        </Panel>
      )}
      {!tools && !error && (
        <>
          <SectionHeading>Your tools</SectionHeading>
          <Panel>
            <div className="grid grid-cols-3 gap-4 px-4 py-5 min-[480px]:grid-cols-4 lg:grid-cols-5">
              {[0, 1, 2, 3, 4].map((i) => (
                <div key={i} className="flex flex-col items-center gap-2">
                  <span className="skeleton size-16 rounded-[20px]" />
                  <span className="skeleton h-3 w-14" />
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}
      {tools && (
        <section aria-label="Your tools">
          <SectionHeading count={tools.length}>Your tools</SectionHeading>
          <Panel>
            <ToolGrid tools={tools} />
          </Panel>
        </section>
      )}
      {draft && (
        <Panel className="animate-rise mt-6">
          <DraftSheet draft={draft} onClose={() => setDraft(null)} />
        </Panel>
      )}
      {drafts && drafts.length > 0 && (
        <section aria-label="Recent drafts">
          <SectionHeading count={drafts.length}>Recent drafts</SectionHeading>
          <Panel>
            <ul className="rows">
              {drafts.map((d) => (
                <li key={d.id} className="relative">
                  <div className="px-1 py-0.5">
                    <button
                      type="button"
                      className="row-hit flex min-h-[var(--row-min)] w-full items-center gap-3 rounded-[14px] px-2.5 text-left text-[15px]"
                      onClick={async () => {
                        try {
                          const id = d.id.replace(/^draft_/, "");
                          setDraft(await api.get<DraftResult>(`/api/drafts/${encodeURIComponent(id)}`));
                        } catch (e) {
                          setError(errorText(e));
                        }
                      }}
                    >
                      <ItemTile item={d} />
                      <span className="min-w-0 flex-1 truncate">{d.title}</span>
                      {d.meta && <span className="meta shrink-0 text-muted">{d.meta}</span>}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
          <p className="px-1 pt-3 text-[12.5px] text-muted">Drafts only. Nothing is ever sent from this app.</p>
        </section>
      )}
    </>
  );
}
