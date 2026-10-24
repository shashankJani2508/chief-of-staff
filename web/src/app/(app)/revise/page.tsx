"use client";
/** Revise: Term -> Course (two taps) -> pack view. The command box searches inside the open pack. */
import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { Catalogue, PackResult } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { CommandCtx } from "@/components/CommandContext";
import { PackView } from "@/components/ResultView";
import { EmptyLine, ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";

const rowBtn = "flex min-h-[var(--row-min)] w-full items-center gap-3 rounded-[var(--radius-sm)] px-3 text-left hover:bg-sunken";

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

  const current = cat?.terms.find((t) => t.term === term);

  return (
    <CommandCtx.Provider value={pack ? { tab: "revise", pack_key: pack.pack_key } : { tab: "revise" }}>
      <div className="sticky top-0 z-20 -mx-4 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <h1 className="px-3 pt-3 text-lg font-semibold tracking-tight">Revise</h1>
      {(term || pack) && (
        <button type="button" className="flex min-h-11 items-center gap-1 px-2 text-sm text-muted hover:text-text" onClick={() => (pack ? setPack(null) : setTerm(null))}>
          <ChevronLeft aria-hidden className="size-4" /> Back
        </button>
      )}
      {error && <ErrorLine text={error} onRetry={() => void loadCat()} />}
      {packLoading && <SkeletonRows count={6} />}
      {pack && !packLoading && <PackView pack={pack} />}
      {!pack && !packLoading && !cat && !error && <SkeletonRows />}
      {!pack && !packLoading && cat && !term && (
        <>
          {cat.terms.length === 0 && <EmptyLine text="No courses yet." />}
          <ul>
            {cat.terms.map((t) => (
              <li key={t.term}>
                <button type="button" className={rowBtn} onClick={() => setTerm(t.term)}>
                  <span className="flex-1 truncate">{t.term}</span>
                  <span className="tabular text-[13px] text-muted">{t.courses.length}</span>
                  <ChevronRight aria-hidden className="size-4 text-muted" />
                </button>
              </li>
            ))}
          </ul>
          <SectionHeading>Interview prep</SectionHeading>
          {!showInterview ? (
            <button type="button" className={rowBtn} onClick={() => setShowInterview(true)}>
              <span className="flex-1">Build an interview pack</span>
              <ChevronRight aria-hidden className="size-4 text-muted" />
            </button>
          ) : (
            <form
              className="grid grid-cols-2 gap-2 px-3"
              onSubmit={(e) => {
                e.preventDefault();
                void openPack(() => api.post<PackResult>("/api/revise/packs/interview", interview));
              }}
            >
              <label className="text-[13px] text-muted">
                Company
                <input required value={interview.company} onChange={(e) => setInterview({ ...interview, company: e.target.value })} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
              </label>
              <label className="text-[13px] text-muted">
                Role
                <input value={interview.role} onChange={(e) => setInterview({ ...interview, role: e.target.value })} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
              </label>
              <button type="submit" className="col-span-2 min-h-11 rounded-[var(--radius-sm)] bg-accent font-semibold text-accent-contrast">
                Build pack
              </button>
            </form>
          )}
        </>
      )}
      {!pack && !packLoading && current && (
        <ul>
          {current.courses.map((c) => (
            <li key={c.id}>
              <button type="button" className={rowBtn} onClick={() => void openPack(() => api.get<PackResult>(`/api/revise/packs/course/${encodeURIComponent(String(c.id))}`))}>
                <span className="flex-1 truncate">{c.name}</span>
                <span className="tabular text-[13px] text-muted">{c.count}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </CommandCtx.Provider>
  );
}
