"use client";
/**
 * Find: the command box (answers and searches) plus a filter panel for a plain file search
 * (GET /api/find?q=&source=&doc_type=&course=&term=). ?q= runs that search on load.
 * When results are on screen, a segmented control filters them by type on the client
 * (All / Files / Emails / Notes / Meetings); it never re-queries or hides anything permanently.
 */
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileText, Mail, NotebookPen, SlidersHorizontal, Users } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { CommandResult, ItemKind, ItemOut, ItemsResult } from "@/lib/types";
import { CommandBox, SUGGESTIONS, runCommand } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { EmptyState, ErrorLine, SectionHeading, Segmented, SkeletonRows } from "@/components/States";

type KindTab = "all" | "files" | "emails" | "notes" | "meetings";
const KIND_TABS: { value: KindTab; label: string; kinds: ItemKind[] | null }[] = [
  { value: "all", label: "All", kinds: null },
  { value: "files", label: "Files", kinds: ["file"] },
  { value: "emails", label: "Emails", kinds: ["email", "draft"] },
  { value: "notes", label: "Notes", kinds: ["note", "keypoint", "brief"] },
  { value: "meetings", label: "Meetings", kinds: ["meeting", "event"] },
];
const inTab = (t: KindTab) => {
  const kinds = KIND_TABS.find((k) => k.value === t)?.kinds;
  return kinds ? (i: ItemOut) => kinds.includes(i.kind) : undefined;
};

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
  const [kindTab, setKindTab] = useState<KindTab>("all");
  const [cmdResult, setCmdResult] = useState<CommandResult | null>(null);

  const shownItems = useMemo(
    () => [...(cmdResult?.type === "items" ? cmdResult.items : []), ...(res && !loading ? res.items : [])],
    [cmdResult, res, loading],
  );
  const filter = useMemo(() => inTab(kindTab), [kindTab]);
  const cmdItems = cmdResult?.type === "items" && cmdResult.items.length > 0;
  const typeTabs =
    shownItems.length > 0 ? (
      <div className="animate-rise -mx-1 overflow-x-auto px-1 pb-1 pt-0.5 [scrollbar-width:none]">
        <Segmented
          label="Result type"
          value={kindTab}
          onChange={setKindTab}
          options={KIND_TABS.map((k) => ({
            value: k.value,
            label: k.label,
            count: k.kinds ? shownItems.filter((i) => k.kinds!.includes(i.kind)).length : shownItems.length,
          }))}
        />
      </div>
    ) : null;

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
      <div className="sticky-glass sticky top-0 z-20 -mx-4 flex items-start gap-2 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <div className="min-w-0 flex-1">
          <CommandBox itemFilter={filter} onResultChange={setCmdResult} aboveResult={cmdItems ? typeTabs : null} />
        </div>
        <button
          type="button"
          aria-label={active ? `Filters (${active} on)` : "Filters"}
          aria-expanded={open}
          aria-controls="find-filters"
          onClick={() => setOpen((o) => !o)}
          className={`press relative flex size-[58px] shrink-0 items-center justify-center rounded-[var(--radius-lg)] border backdrop-blur-xl shadow-[inset_0_1px_0_var(--glass-highlight),var(--shadow-1)] ${open || active ? "rail-active border-transparent text-accent" : "border-line-strong bg-raised text-muted hover:text-text"}`}
        >
          <SlidersHorizontal aria-hidden className="size-[18px]" />
          {active > 0 && (
            <span aria-hidden className="tabular bg-grad absolute -right-1 -top-1 flex size-5 items-center justify-center rounded-full text-[11px] font-bold text-white shadow-[0_0_10px_var(--glow)]">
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
      {!cmdItems && typeTabs}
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
              <ItemList items={res.items} filter={filter} emptyText={res.empty_text ?? "Nothing matched."} label="Files" />
            )}
          </div>
        </section>
      )}
      {!res && !loading && !error && (
        <div className="find-hint stagger px-1 pt-8 md:pt-12">
          <p className="text-[12.5px] font-semibold uppercase tracking-[0.14em] text-muted" style={{ "--i": 0 } as React.CSSProperties}>
            Find
          </p>
          <p className="font-display mt-1.5 text-[40px] font-bold leading-[1.02] tracking-[-0.04em] md:text-[56px]" style={{ "--i": 1 } as React.CSSProperties}>
            <span className="text-grad">What are you looking for?</span>
          </p>
          <p className="mt-3 max-w-md text-[15px] text-muted" style={{ "--i": 2 } as React.CSSProperties}>
            Files, emails, notes and meetings, each answer with its source.
          </p>
          <ul className="mt-5 grid max-w-md grid-cols-4 gap-2" aria-hidden style={{ "--i": 3 } as React.CSSProperties}>
            {[
              { icon: FileText, label: "Files", src: "drive" },
              { icon: Mail, label: "Emails", src: "gmail" },
              { icon: NotebookPen, label: "Notes", src: "keep" },
              { icon: Users, label: "Meetings", src: "granola" },
            ].map(({ icon: Icon, label, src }) => (
              <li key={label} className="flex flex-col items-center gap-1.5 text-[12px] font-medium text-muted">
                <span className="src-tile size-11 rounded-[14px]" data-src={src}>
                  <Icon className="size-[18px]" />
                </span>
                {label}
              </li>
            ))}
          </ul>
          <ul className="mt-6 flex flex-wrap gap-2" aria-label="Examples" style={{ "--i": 4 } as React.CSSProperties}>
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
