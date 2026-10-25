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
import { EmptyState, ErrorLine, PageHeader, Panel, SectionHeading, Segmented, SkeletonRows } from "@/components/States";

type Course = Catalogue["terms"][number]["courses"][number];

function abbrev(c: Course): string {
  const alias = c.aliases.find((a) => /^[A-Z&]{2,5}$/.test(a));
  if (alias) return alias;
  const words = c.name.split(/\s+/).filter((w) => /^[A-Za-z]/.test(w) && !/^(of|and|the|for|&)$/i.test(w));
  return words.slice(0, 3).map((w) => w[0].toUpperCase()).join("") || c.name.slice(0, 2);
}

function CourseTile({ course, max, onOpen }: { course: Course; max: number; onOpen: () => void }) {
  const tone = tileTone(course.name);
  const pct = max > 0 ? Math.max(6, Math.round((course.count / max) * 100)) : 0;
  return (
    <button
      type="button"
      onClick={onOpen}
      data-src-card={tone}
      className="course-card group flex h-full min-h-[150px] w-full flex-col justify-between p-4 text-left focus-visible:outline-offset-2"
    >
      <span className="flex w-full items-start justify-between gap-2">
        <span aria-hidden className="src-tile h-11 w-auto min-w-11 rounded-[14px] px-2.5 font-display text-[18px] font-bold leading-none" data-src={tone}>
          {abbrev(course)}
        </span>
        <ChevronRight aria-hidden className="mt-2.5 size-4 text-muted transition-transform duration-[var(--dur-base)] group-hover:translate-x-1 group-hover:text-text" />
      </span>
      <span className="mt-4 block w-full min-w-0">
        <span className="font-display line-clamp-2 block text-[16.5px] font-semibold leading-snug tracking-[-0.015em]">{course.name}</span>
        <span className="mt-2.5 flex items-center gap-2.5">
          <span aria-hidden className="h-1.5 flex-1 overflow-hidden rounded-full bg-sunken">
            <span
              className="block h-full rounded-full"
              style={{ width: `${pct}%`, background: "linear-gradient(90deg, var(--src), var(--src2))", boxShadow: "0 0 10px var(--src)" }}
            />
          </span>
          <span className="tabular shrink-0 text-[12.5px] font-medium text-muted">{course.count === 1 ? "1 item" : `${course.count} items`}</span>
        </span>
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
      <div className="sticky-glass sticky top-0 z-30 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader
        title="Revise"
        eyebrow="Revise & prep"
        context={cat && !pack && !packLoading ? <span>{terms.reduce((n, t) => n + t.courses.length, 0)} courses across {terms.length === 1 ? "1 term" : `${terms.length} terms`}</span> : null}
      />
      {(pack || packLoading) && (
        <button type="button" className="btn -ml-1 mt-2 pl-3" onClick={() => setPack(null)}>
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
            <div key={i} className="skeleton h-[150px] rounded-[var(--radius-lg)]" />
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
            <div className="mt-5 overflow-x-auto pb-1">
              <Segmented label="Term" value={current?.term ?? ""} onChange={(v) => setTerm(v)} options={terms.map((t) => ({ value: t.term, label: t.term }))} />
            </div>
          )}
          {current && (
            <section aria-label={current.term}>
              <SectionHeading count={current.courses.length}>{current.term}</SectionHeading>
              <ul className="stagger grid grid-cols-2 gap-3 lg:grid-cols-3">
                {current.courses.map((c, i) => (
                  <li key={c.id} className="min-w-0" style={{ "--i": i } as React.CSSProperties}>
                    <CourseTile course={c} max={Math.max(...current.courses.map((x) => x.count))} onOpen={() => void openPack(() => api.get<PackResult>(`/api/revise/packs/course/${encodeURIComponent(String(c.id))}`))} />
                  </li>
                ))}
              </ul>
            </section>
          )}

          <SectionHeading>Interview prep</SectionHeading>
          <Panel>
            {!showInterview ? (
              <button type="button" className="row-hit flex min-h-[68px] w-full items-center gap-3.5 px-4 text-left" onClick={() => setShowInterview(true)}>
                <span aria-hidden className="src-tile size-10 rounded-[13px]" data-src="nexus">
                  <BriefcaseBusiness className="size-[18px]" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="font-display block truncate text-[16px] font-semibold">Build an interview pack</span>
                  <span className="block truncate text-[13px] text-muted">Company and role, every note in one place</span>
                </span>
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
