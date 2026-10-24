"use client";
/** Tools: one-tap links (GET /api/tools) and recent drafts (GET /api/drafts) that open the draft sheet. */
import { useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";
import type { DraftResult, ItemOut } from "@/lib/types";
import { CommandBox, runCommand } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { ItemTile } from "@/components/ItemRow";
import { DraftSheet } from "@/components/ResultView";
import { EmptyState, ErrorLine, PageHeader, Panel, SectionHeading, SkeletonRows } from "@/components/States";

export default function ToolsPage() {
  const [tools, setTools] = useState<ItemOut[] | null>(null);
  const [drafts, setDrafts] = useState<ItemOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<DraftResult | null>(null);

  async function load() {
    setError(null);
    try {
      const [t, d] = await Promise.all([api.get<ItemOut[]>("/api/tools"), api.get<ItemOut[]>("/api/drafts").catch(() => [])]);
      setTools(t);
      setDrafts(d);
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void load());
  }, []);

  return (
    <>
      <div className="sticky top-0 z-20 -mx-4 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader title="Tools" context={tools && tools.length > 0 ? <span>Each opens in a new tab.</span> : null} />
      {error && (
        <Panel className="mt-4">
          <ErrorLine text={error} onRetry={() => void load()} />
        </Panel>
      )}
      {!tools && !error && (
        <>
          <SectionHeading>Your tools</SectionHeading>
          <Panel>
            <SkeletonRows count={3} />
          </Panel>
        </>
      )}
      {tools && (
        <section aria-label="Your tools">
          <SectionHeading count={tools.length}>Your tools</SectionHeading>
          <Panel>
            {tools.length === 0 ? (
              <EmptyState text="No tools configured yet." chip="what's due this week" onChip={() => runCommand("what's due this week")} />
            ) : (
              <ItemList items={tools} linkKind tile="letter" emptyText="No tools yet." label="Tools" />
            )}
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
                      className="row-hit flex min-h-[var(--row-min)] w-full items-center gap-3 rounded-[10px] px-2.5 text-left text-[15px]"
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
                      {d.meta && <span className="tabular shrink-0 text-[13px] text-muted">{d.meta}</span>}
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
