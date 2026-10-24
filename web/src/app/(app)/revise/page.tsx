"use client";
/**
 * Revise: pick a term (segmented control when there is more than one), then tap a course tile to
 * open its pack. The command box searches inside the open pack. Interview prep builds its own pack.
 */
import { useEffect, useState } from "react";
import { BriefcaseBusiness, ChevronLeft, ChevronRight } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { Catalogue, PackResult } from "@/lib/types";
import { tileTone } from "@/lib/ui";
import { CommandBox, runCommand } from "@/components/CommandBox";
import { CommandCtx } from "@/components/CommandContext";
import { PackView } from "@/components/ResultView";
import { EmptyState, ErrorLine, PageHeader, Panel, SectionHeading, SkeletonRows } from "@/components/States";

type Course = Catalogue["terms"][number]["courses"][number];

function abbrev(c: Course): string {
  const alias = c.aliases.find((a) => /^[A-Z&]{2,5}$/.test(a));
  if (alias) return alias;
  const words = c.name.split(/\s+/).filter((w) => /^[A-Za-z]/.test(w) && !/^(of|and|the|for|&)$/i.test(w));
  return words.slice(0, 3).map((w) => w[0].toUpperCase()).join("") || c.name.slice(0, 2);
}

function CourseTile({ course, onOpen }: { course: Course; onOpen: () => void }) {
  const tone = tileTone(course.name);
  return (
    <button
      type="button"
      onClick={onOpen}
      className="panel group flex h-full min-h-[112px] w-full flex-col justify-between p-4 text-left shadow-none transition-[border-color,background-color] duration-[var(--dur-fast)] hover:border-line-strong hover:bg-hover active:bg-sunken focus-visible:outline-offset-2"
    >
      <span className="flex w-full items-start justify-between gap-2">
        <span aria-hidden className="src-tile h-10 w-auto min-w-10 rounded-xl px-2.5 font-display text-[20px] leading-none" data-src={tone}>
          {abbrev(course)}
        </span>
        <ChevronRight aria-hidden className="mt-2 size-4 text-faint transition-transform duration-[var(--dur-base)] group-hover:translate-x-0.5 group-hover:text-muted" />
      </span>
      <span className="mt-3 block w-full min-w-0">
        <span className="line-clamp-2 block text-[15px] font-medium leading-snug">{course.name}</span>
        <span className="tabular mt-0.5 block text-[13px] text-muted">{course.count === 1 ? "1 item" : `${course.count} items`}</span>
      </span>
    </button>
  );
}

export default function RevisePage() {
  const [cat, setCat] = useState<Catalogue | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [term, setTerm] = useState<string | null>(null);
  const [pack, setPack] = useState<PackResult | null>(null);
  const [packLoading, setPackLoading] = useState(false);
  const [interview, setInterview] = useState({ company: "", role: "" });
  const [showInterview, setShowInterview] = useState(false);

  async function loadCat() {
    setError(null);
    try {
      setCat(await api.get<Catalogue>("/api/revise/catalogue"));
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void loadCat());
  }, []);

  async function openPack(fn: () => Promise<PackResult>) {
    setPackLoading(true);
    setError(null);
    try {
      setPack(await fn());
    } catch (e) {
      setError(errorText(e));
    } finally {
      setPackLoading(false);
    }
  }

  const terms = cat?.terms ?? [];
  const current = terms.find((t) => t.term === term) ?? terms[0];

  return (
    <CommandCtx.Provider value={pack ? { tab: "revise", pack_key: pack.pack_key } : { tab: "revise" }}>
      <div className="sticky top-0 z-20 -mx-4 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader
        title="Revise"
        context={cat && !pack && !packLoading ? <span>{terms.reduce((n, t) => n + t.courses.length, 0)} courses across {terms.length === 1 ? "1 term" : `${terms.length} terms`}</span> : null}
      />
      {(pack || packLoading) && (
        <button type="button" className="-ml-1 mt-2 inline-flex min-h-11 items-center gap-1 rounded-full pl-2 pr-4 text-sm font-medium text-muted hover:bg-sunken hover:text-text" onClick={() => setPack(null)}>
          <ChevronLeft aria-hidden className="size-4" /> All courses
        </button>
      )}
      {error && (
        <Panel className="mt-4">
          <ErrorLine text={error} onRetry={() => void loadCat()} />
        </Panel>
      )}
      {packLoading && (
        <Panel className="mt-2">
          <SkeletonRows count={6} />
        </Panel>
      )}
      {pack && !packLoading && (
        <Panel className="animate-rise mt-2">
          <PackView pack={pack} />
        </Panel>
      )}
      {!pack && !packLoading && !cat && !error && (
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-3">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="skeleton h-[112px] rounded-[var(--radius-lg)]" />
          ))}
        </div>
      )}
      {!pack && !packLoading && cat && (
        <>
          {terms.length === 0 && (
            <Panel className="mt-6">
              <EmptyState text="No courses yet." chip="what's due this week" onChip={() => runCommand("what's due this week")} />
            </Panel>
          )}
          {terms.length > 1 && (
            <div role="tablist" aria-label="Term" className="mt-5 inline-flex max-w-full gap-1 overflow-x-auto rounded-full border border-line bg-raised p-1 shadow-[var(--shadow-1)]">
              {terms.map((t) => {
                const on = t.term === current?.term;
                return (
                  <button
                    key={t.term}
                    type="button"
                    role="tab"
                    aria-selected={on}
                    onClick={() => setTerm(t.term)}
                    className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-medium transition-colors ${on ? "bg-ink text-ink-contrast" : "text-muted hover:text-text"}`}
                  >
                    {t.term}
                  </button>
                );
              })}
            </div>
          )}
          {current && (
            <section aria-label={current.term}>
              <SectionHeading count={current.courses.length}>{current.term}</SectionHeading>
              <ul className="grid grid-cols-2 gap-3 lg:grid-cols-3">
                {current.courses.map((c) => (
                  <li key={c.id} className="min-w-0">
                    <CourseTile course={c} onOpen={() => void openPack(() => api.get<PackResult>(`/api/revise/packs/course/${encodeURIComponent(String(c.id))}`))} />
                  </li>
                ))}
              </ul>
            </section>
          )}

          <SectionHeading>Interview prep</SectionHeading>
          <Panel>
            {!showInterview ? (
              <button type="button" className="row-hit flex min-h-[60px] w-full items-center gap-3 px-3.5 text-left" onClick={() => setShowInterview(true)}>
                <span aria-hidden className="src-tile" data-src="nexus">
                  <BriefcaseBusiness className="size-4" />
                </span>
                <span className="min-w-0 flex-1 truncate">Build an interview pack</span>
                <ChevronRight aria-hidden className="size-4 text-faint" />
              </button>
            ) : (
              <form
                className="grid grid-cols-1 gap-3 p-4 min-[420px]:grid-cols-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  void openPack(() => api.post<PackResult>("/api/revise/packs/interview", interview));
                }}
              >
                <label className="text-[12.5px] font-medium text-muted">
                  Company
                  <input required value={interview.company} onChange={(e) => setInterview({ ...interview, company: e.target.value })} className="field mt-1.5" />
                </label>
                <label className="text-[12.5px] font-medium text-muted">
                  Role
                  <input value={interview.role} onChange={(e) => setInterview({ ...interview, role: e.target.value })} className="field mt-1.5" />
                </label>
                <div className="flex justify-end gap-2 min-[420px]:col-span-2">
                  <button type="button" className="min-h-11 rounded-full px-4 text-sm text-muted hover:bg-sunken hover:text-text" onClick={() => setShowInterview(false)}>
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary">
                    Build pack
                  </button>
                </div>
              </form>
            )}
          </Panel>
        </>
      )}
    </CommandCtx.Provider>
  );
}
