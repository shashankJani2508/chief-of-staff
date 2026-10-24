"use client";
/** Today: Overdue (only when non-empty, first), Today, Coming up, Week ahead. ?open=<id> opens a row. */
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RotateCw } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { TodayOut } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { fmtIst } from "@/components/ItemDescription";
import { EmptyLine, ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";

function TodayInner() {
  const openId = useSearchParams().get("open");
  const [data, setData] = useState<TodayOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (refresh = false) => {
    setError(null);
    if (refresh) setRefreshing(true);
    try {
      setData(refresh ? await api.post<TodayOut>("/api/today/refresh") : await api.get<TodayOut>("/api/today"));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  const sections = (data?.sections ?? []).filter((s) => s.items.length > 0 || s.key === "today");
  const total = sections.reduce((n, s) => n + s.items.length, 0);

  return (
    <>
      <div className="sticky top-0 z-20 -mx-4 bg-surface px-4 pb-2 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <div className="flex items-center justify-between">
        <h1 className="px-3 pt-3 text-lg font-semibold tracking-tight">Today</h1>
        <button
          type="button"
          onClick={() => void load(true)}
          aria-label="Refresh"
          disabled={refreshing}
          className="mt-2 flex size-11 items-center justify-center rounded-[var(--radius-sm)] text-muted hover:text-text"
        >
          <RotateCw aria-hidden className={`size-4 ${refreshing ? "animate-spin" : ""}`} />
        </button>
      </div>
      {error && <ErrorLine text={error} onRetry={() => void load()} />}
      {!data && !error && <SkeletonRows count={6} />}
      {data && total === 0 && <EmptyLine text="Nothing due. Enjoy the quiet." />}
      {data &&
        total > 0 &&
        sections.map((s) => (
          <section key={s.key} aria-labelledby={`sec-${s.key}`}>
            <SectionHeading tone={s.tone}>
              <span id={`sec-${s.key}`}>{s.title}</span>
            </SectionHeading>
            <ItemList
              items={s.items}
              openId={openId}
              emptyText="Nothing today."
              label={s.title}
              onRestored={() => void load()}
            />
          </section>
        ))}
      {data?.synced_at && <p className="px-3 pt-6 text-[12px] text-muted">Synced {fmtIst(data.synced_at)}</p>}
    </>
  );
}

export default function TodayPage() {
  return (
    <Suspense fallback={<SkeletonRows count={6} />}>
      <TodayInner />
    </Suspense>
  );
}
