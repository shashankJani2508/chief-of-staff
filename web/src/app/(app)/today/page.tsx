"use client";
/**
 * Today: "Today", the IST date and a one-line count of what is due, then Overdue (only when non-empty,
 * first), Today, Coming up, Week ahead. ?open=<id> opens a row.
 */
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RotateCw } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { Section, TodayOut } from "@/lib/types";
import { istLongDate, plural } from "@/lib/ui";
import { CommandBox, runCommand } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { fmtIst } from "@/components/ItemDescription";
import { EmptyState, ErrorLine, PageHeader, SectionHeading, SkeletonRows } from "@/components/States";

function summaryOf(sections: Section[]) {
  const overdue = sections.find((s) => s.key === "overdue")?.items.length ?? 0;
  const today = sections.find((s) => s.key === "today")?.items ?? [];
  const deadlines = today.filter((i) => i.kind === "deadline").length;
  const events = today.filter((i) => i.kind === "event" || i.kind === "meeting").length;
  const other = today.length - deadlines - events;
  const parts: string[] = [];
  if (deadlines) parts.push(plural(deadlines, "deadline"));
  if (events) parts.push(plural(events, "event"));
  if (other) parts.push(plural(other, "task"));
  return { overdue, todayText: parts.length ? `${parts.join(" · ")} today` : "Nothing else today" };
}

function TodayHeader({ data, onRefresh, refreshing }: { data: TodayOut | null; onRefresh: () => void; refreshing: boolean }) {
  // The date comes from the device clock rendered in IST; it re-reads every minute so it rolls over at midnight.
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    queueMicrotask(() => setNow(new Date()));
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  const s = data ? summaryOf(data.sections ?? []) : null;
  return (
    <PageHeader
      title="Today"
      action={
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh"
          disabled={refreshing}
          className="-mr-2 flex size-11 items-center justify-center rounded-full text-muted transition-colors hover:bg-sunken hover:text-text"
        >
          <RotateCw aria-hidden className={`size-4 ${refreshing ? "animate-spin" : ""}`} />
        </button>
      }
      context={
        <>
          <span className="w-full text-text sm:w-auto" data-testid="today-date">
            {now ? istLongDate(now) : <span className="skeleton inline-block h-4 w-36 align-middle" />}
          </span>
          {s && s.overdue > 0 && (
            <span className="whitespace-nowrap font-medium text-warning">
              <span aria-hidden className="mr-2 hidden font-normal text-faint sm:inline">·</span>
              {s.overdue} overdue
            </span>
          )}
          {s && (
            <span className="whitespace-nowrap" data-testid="today-summary">
              <span aria-hidden className={`mr-2 text-faint ${s.overdue > 0 ? "" : "hidden sm:inline"}`}>·</span>
              {s.todayText}
            </span>
          )}
        </>
      }
    />
  );
}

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
      <TodayHeader data={data} onRefresh={() => void load(true)} refreshing={refreshing} />
      {error && (
        <div className="list-plain mt-4">
          <ErrorLine text={error} onRetry={() => void load()} />
        </div>
      )}
      {!data && !error && (
        <>
          <SectionHeading>Today</SectionHeading>
          <div className="list-plain">
            <SkeletonRows count={5} />
          </div>
        </>
      )}
      {data && total === 0 && (
        <div className="list-plain mt-6">
          <EmptyState text="Nothing due today." chip="what's due this week" onChip={() => runCommand("what's due this week")} />
        </div>
      )}
      {data &&
        total > 0 &&
        sections.map((s) => (
          <section key={s.key} aria-labelledby={`sec-${s.key}`}>
            <SectionHeading tone={s.tone} count={s.items.length}>
              <span id={`sec-${s.key}`}>{s.title}</span>
            </SectionHeading>
            <div className="list-plain">
              <ItemList items={s.items} openId={openId} emptyText="Nothing else today." label={s.title} onRestored={() => void load()} />
            </div>
          </section>
        ))}
      {data?.synced_at && (
        <p className="flex items-center gap-2 px-1 pt-8 text-[12px] text-muted">
          <span aria-hidden className="size-1.5 rounded-full bg-success" />
          Synced {fmtIst(data.synced_at)} IST
        </p>
      )}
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
