"use client";
/**
 * Find: the command box (answers and searches) plus a filter popover for a plain file search
 * (GET /api/find?q=&source=&doc_type=&course=&term=). ?q= runs that search on load.
 */
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { SlidersHorizontal } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { ItemsResult } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { EmptyLine, ErrorLine, SkeletonRows } from "@/components/States";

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
      <div className="sticky top-0 z-20 -mx-4 flex items-start gap-1 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <div className="min-w-0 flex-1">
          <CommandBox />
        </div>
        <button
          type="button"
          aria-label={active ? `Filters (${active} on)` : "Filters"}
          aria-expanded={open}
          aria-controls="find-filters"
          onClick={() => setOpen((o) => !o)}
          className={`flex size-12 shrink-0 items-center justify-center rounded-[var(--radius-md)] ${active ? "text-accent" : "text-muted"} hover:bg-sunken`}
        >
          <SlidersHorizontal aria-hidden className="size-5" />
        </button>
      </div>
      {open && (
        <form
          id="find-filters"
          className="animate-rise mb-2 grid grid-cols-2 gap-2 rounded-[var(--radius-md)] border border-line bg-raised p-3 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            setOpen(false);
            void search(filters);
          }}
        >
          <label className="col-span-2 text-[13px] text-muted">
            Words
            <input value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
          </label>
          <Select label="Source" value={filters.source} options={SOURCES} onChange={(v) => setFilters({ ...filters, source: v })} />
          <Select label="Type" value={filters.doc_type} options={TYPES} onChange={(v) => setFilters({ ...filters, doc_type: v })} />
          <label className="text-[13px] text-muted">
            Course
            <input value={filters.course} onChange={(e) => setFilters({ ...filters, course: e.target.value })} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
          </label>
          <label className="text-[13px] text-muted">
            Term
            <input value={filters.term} onChange={(e) => setFilters({ ...filters, term: e.target.value })} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
          </label>
          <div className="col-span-2 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setFilters({ q: filters.q, source: "", doc_type: "", course: "", term: "" })}
              className="min-h-11 rounded-[var(--radius-sm)] px-4 text-muted hover:bg-sunken"
            >
              Clear
            </button>
            <button type="submit" className="min-h-11 rounded-[var(--radius-sm)] bg-accent px-4 font-semibold text-accent-contrast">
              Search
            </button>
          </div>
        </form>
      )}
      <h1 className="sr-only">Find</h1>
      {loading && <SkeletonRows />}
      {error && <ErrorLine text={error} onRetry={() => void search(filters)} />}
      {res && !loading && <ItemList items={res.items} emptyText={res.empty_text ?? "Nothing matched."} label="Files" />}
      {!res && !loading && !error && (
        <div className="find-hint">
          <EmptyLine text="Type what you are looking for." />
        </div>
      )}
    </>
  );
}

function Select({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return (
    <label className="text-[13px] text-muted">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-2 text-[15px] text-text">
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
