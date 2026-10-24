"use client";
/**
 * Find: the command box (answers and searches) plus a filter panel for a plain file search
 * (GET /api/find?q=&source=&doc_type=&course=&term=). ?q= runs that search on load.
 */
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { SlidersHorizontal } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { ItemsResult } from "@/lib/types";
import { CommandBox, SUGGESTIONS, runCommand } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { EmptyState, ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";

const SOURCES = ["", "drive", "laptop", "gmail", "granola", "keep", "nexus"];
const TYPES = ["", "pdf", "slides", "sheet", "doc", "email", "note", "meeting"];

function FindInner() {
  const params = useSearchParams();
  const [filters, setFilters] = useState({
    q: params.get("q") ?? "",
    source: params.get("source") ?? "",
    doc_type: params.get("doc_type") ?? "",
    course: params.get("course") ?? "",
    term: params.get("term") ?? "",
  });
  const [open, setOpen] = useState(false);
  const [res, setRes] = useState<ItemsResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const search = useCallback(async (f: typeof filters) => {
    const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
    if (!qs) {
      setRes(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setRes(await api.get<ItemsResult>(`/api/find?${qs}`));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (params.get("q")) queueMicrotask(() => void search(filters));
    // run once for deep links only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const active = Object.entries(filters).filter(([k, v]) => k !== "q" && v).length;

  return (
    <>
      <div className="sticky top-0 z-20 -mx-4 flex items-start gap-2 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <div className="min-w-0 flex-1">
          <CommandBox />
        </div>
        <button
          type="button"
          aria-label={active ? `Filters (${active} on)` : "Filters"}
          aria-expanded={open}
          aria-controls="find-filters"
          onClick={() => setOpen((o) => !o)}
          className={`relative flex size-[52px] shrink-0 items-center justify-center rounded-[var(--radius-lg)] border shadow-[var(--shadow-1)] transition-colors ${open || active ? "border-accent bg-accent-soft text-accent" : "border-line bg-raised text-muted hover:border-line-strong hover:text-text"}`}
        >
          <SlidersHorizontal aria-hidden className="size-[18px]" />
          {active > 0 && (
            <span aria-hidden className="tabular absolute -right-1 -top-1 flex size-5 items-center justify-center rounded-full bg-accent text-[11px] font-semibold text-accent-contrast">
              {active}
            </span>
          )}
        </button>
      </div>
      {open && (
        <form
          id="find-filters"
          className="panel animate-rise mb-2 mt-1 grid grid-cols-2 gap-3 p-4 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            setOpen(false);
            void search(filters);
          }}
        >
          <p className="col-span-2 text-[13px] font-semibold text-text">Filter files</p>
          <label className="col-span-2 text-[12.5px] font-medium text-muted">
            Words
            <input value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} className="field mt-1.5" />
          </label>
          <Select label="Source" value={filters.source} options={SOURCES} onChange={(v) => setFilters({ ...filters, source: v })} />
          <Select label="Type" value={filters.doc_type} options={TYPES} onChange={(v) => setFilters({ ...filters, doc_type: v })} />
          <label className="text-[12.5px] font-medium text-muted">
            Course
            <input value={filters.course} onChange={(e) => setFilters({ ...filters, course: e.target.value })} className="field mt-1.5" />
          </label>
          <label className="text-[12.5px] font-medium text-muted">
            Term
            <input value={filters.term} onChange={(e) => setFilters({ ...filters, term: e.target.value })} className="field mt-1.5" />
          </label>
          <div className="col-span-2 flex justify-end gap-2 pt-1">
            <button type="button" onClick={() => setFilters({ q: filters.q, source: "", doc_type: "", course: "", term: "" })} className="min-h-11 rounded-full px-4 text-muted hover:bg-sunken hover:text-text">
              Clear
            </button>
            <button type="submit" className="btn btn-primary">
              Search
            </button>
          </div>
        </form>
      )}
      <h1 className="sr-only">Find</h1>
      {loading && (
        <div className="list-plain mt-6">
          <SkeletonRows />
        </div>
      )}
      {error && (
        <div className="list-plain mt-6">
          <ErrorLine text={error} onRetry={() => void search(filters)} />
        </div>
      )}
      {res && !loading && (
        <section aria-label="Files">
          <SectionHeading count={res.items.length}>Files</SectionHeading>
          <div className="list-plain">
            {res.items.length === 0 ? (
              <EmptyState text={res.empty_text ?? "Nothing matched."} />
            ) : (
              <ItemList items={res.items} emptyText={res.empty_text ?? "Nothing matched."} label="Files" />
            )}
          </div>
        </section>
      )}
      {!res && !loading && !error && (
        <div className="find-hint px-1 pt-8 md:pt-12">
          <p className="font-display text-[26px] leading-tight md:text-[30px]">Type what you are looking for.</p>
          <ul className="mt-4 flex flex-wrap gap-2" aria-label="Examples">
            {SUGGESTIONS.find.map((s) => (
              <li key={s}>
                <button type="button" className="chip" onClick={() => runCommand(s)}>
                  {s}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function Select({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return (
    <label className="text-[12.5px] font-medium text-muted">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="field mt-1.5 px-2.5">
        {options.map((o) => (
          <option key={o} value={o}>
            {o ? o.charAt(0).toUpperCase() + o.slice(1) : "Any"}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function FindPage() {
  return (
    <Suspense fallback={<SkeletonRows />}>
      <FindInner />
    </Suspense>
  );
}
