"use client";
/** Tools: one-tap links (GET /api/tools) and recent drafts (GET /api/drafts) that open the draft sheet. */
import { useEffect, useState } from "react";
import { PenLine } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { DraftResult, ItemOut } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { DraftSheet } from "@/components/ResultView";
import { ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";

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
      <h1 className="px-3 pt-3 text-lg font-semibold tracking-tight">Tools</h1>
      {error && <ErrorLine text={error} onRetry={() => void load()} />}
      {!tools && !error && <SkeletonRows />}
      {tools && <ItemList items={tools} linkKind emptyText="No tools yet." label="Tools" />}
      {draft && <DraftSheet draft={draft} onClose={() => setDraft(null)} />}
      {drafts && drafts.length > 0 && (
        <>
          <SectionHeading>Recent drafts</SectionHeading>
          <ul className="divide-y divide-line">
            {drafts.map((d) => (
              <li key={d.id}>
                <button
                  type="button"
                  className="flex min-h-[var(--row-min)] w-full items-center gap-3 rounded-[var(--radius-sm)] px-3 text-left hover:bg-sunken"
                  onClick={async () => {
                    try {
                      const id = d.id.replace(/^draft_/, "");
                      setDraft(await api.get<DraftResult>(`/api/drafts/${encodeURIComponent(id)}`));
                    } catch (e) {
                      setError(errorText(e));
                    }
                  }}
                >
                  <PenLine aria-hidden className="size-[18px] shrink-0 text-muted" />
                  <span className="min-w-0 flex-1 truncate">{d.title}</span>
                  {d.meta && <span className="tabular text-[13px] text-muted">{d.meta}</span>}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
