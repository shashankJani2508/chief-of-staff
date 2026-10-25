"use client";
/**
 * Today: a hero (greeting + live IST clock, big gradient "Today", the IST date, animated counts of
 * overdue / today / coming up), a "Next up" focus card, a timeline strip of today's timed items by
 * IST hour, then the sections (Overdue first when non-empty, Today, Coming up, Week ahead).
 * Everything is derived from GET /api/today; nothing is invented. ?open=<id> opens a row.
 */
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowUpRight, Clock3, RotateCw } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { ItemOut, Section, TodayOut } from "@/lib/types";
import { useCountUp, useNow } from "@/lib/hooks";
import { greeting, istClock, istDayKey, istHourFloat, istLongDate, minutesUntil, plural, relativeIn } from "@/lib/ui";
import { CommandBox, runCommand } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { ItemTile, kindLabel } from "@/components/ItemRow";
import { fmtIst } from "@/components/ItemDescription";
import { EmptyState, ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";
import { useToast } from "@/components/Toast";

function countsOf(sections: Section[]) {
  const overdue = sections.find((s) => s.key === "overdue")?.items.length ?? 0;
  const today = sections.find((s) => s.key === "today")?.items ?? [];
  const later = sections.filter((s) => s.key !== "overdue" && s.key !== "today").reduce((n, s) => n + s.items.length, 0);
  const deadlines = today.filter((i) => i.kind === "deadline").length;
  const events = today.filter((i) => i.kind === "event" || i.kind === "meeting").length;
  const other = today.length - deadlines - events;
  const parts: string[] = [];
  if (deadlines) parts.push(plural(deadlines, "deadline"));
  if (events) parts.push(plural(events, "event"));
  if (other) parts.push(plural(other, "task"));
  return { overdue, today: today.length, later, todayText: parts.length ? `${parts.join(" · ")} today` : "Nothing else today" };
}

/** Scroll to a row and open its description (used by Next up and the timeline). */
function revealRow(id: string) {
  const row = document.querySelector<HTMLElement>(`[data-item-id="${CSS.escape(id)}"]`);
  if (!row) return;
  row.scrollIntoView({ behavior: "smooth", block: "center" });
  const toggle = row.querySelector<HTMLButtonElement>("button[aria-expanded]");
  if (toggle && toggle.getAttribute("aria-expanded") !== "true") toggle.click();
  toggle?.focus({ preventScroll: true });
}

function CountChip({ n, label, tone, target }: { n: number; label: string; tone: "warning" | "accent" | "muted"; target: string }) {
  const v = useCountUp(n);
  const styles =
    tone === "warning"
      ? "border-[color-mix(in_oklab,var(--warning)_40%,transparent)] bg-warning-soft text-warning shadow-[0_10px_30px_-14px_var(--warning)]"
      : tone === "accent"
        ? "border-[color-mix(in_oklab,var(--accent)_35%,transparent)] bg-accent-soft text-accent shadow-[0_10px_30px_-14px_var(--glow)]"
        : "border-line bg-raised text-muted";
  return (
    <button
      type="button"
      onClick={() => document.getElementById(target)?.scrollIntoView({ behavior: "smooth", block: "start" })}
      className={`press flex min-h-11 items-center gap-2 rounded-full border px-3.5 backdrop-blur-xl ${styles}`}
    >
      <span className="font-display tabular text-[20px] font-bold leading-none">{v}</span>
      <span className="text-[13px] font-semibold">{label}</span>
    </button>
  );
}

function Hero({ data, now, onRefresh, refreshing }: { data: TodayOut | null; now: Date | null; onRefresh: () => void; refreshing: boolean }) {
  const c = data ? countsOf(data.sections ?? []) : null;
  return (
    <header className="relative px-1 pb-2 pt-6 md:pt-8" style={{ "--i": 0 } as React.CSSProperties}>
      <div className="flex items-start justify-between gap-2">
        <p className="flex min-h-6 items-center gap-2 text-[12.5px] font-semibold uppercase tracking-[0.14em] text-muted">
          {now ? (
            <>
              {greeting(now)}
              <span aria-hidden className="size-1 rounded-full bg-grad" />
              <span className="tabular">{istClock(now)} IST</span>
            </>
          ) : (
            <span className="skeleton inline-block h-3.5 w-40" />
          )}
        </p>
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh"
          disabled={refreshing}
          className="press -mr-1 -mt-2 flex size-11 items-center justify-center rounded-full border border-line bg-raised text-muted backdrop-blur-xl hover:text-text"
        >
          <RotateCw aria-hidden className={`size-4 ${refreshing ? "animate-spin" : ""}`} />
        </button>
      </div>
      <h1 className="font-display mt-1 text-[64px] font-extrabold leading-[0.95] tracking-[-0.05em] md:text-[96px]">
        <span className="text-grad">Today</span>
      </h1>
      <p className="font-display mt-2 text-[20px] font-medium tracking-[-0.02em] text-text md:text-[24px]" data-testid="today-date">
        {now ? istLongDate(now) : <span className="skeleton inline-block h-5 w-48 align-middle" />}
      </p>
      <div className="mt-4 flex flex-wrap gap-2" data-testid="today-summary" aria-label={c ? `${c.overdue} overdue. ${c.todayText}. ${c.later} coming up.` : undefined}>
        {c ? (
          <>
            {c.overdue > 0 && <CountChip n={c.overdue} label="overdue" tone="warning" target="sec-overdue" />}
            <CountChip n={c.today} label="today" tone="accent" target="sec-today" />
            <CountChip n={c.later} label="coming up" tone="muted" target="sec-later" />
          </>
        ) : (
          [0, 1, 2].map((i) => <span key={i} className="skeleton h-11 w-28 rounded-full" />)
        )}
      </div>
    </header>
  );
}

function NextUp({ items, now }: { items: ItemOut[]; now: Date }) {
  const next = useMemo(() => {
    let best: { item: ItemOut; mins: number } | null = null;
    for (const it of items) {
      if (it.overdue) continue;
      const m = minutesUntil(it.due_at, now.getTime());
      if (m === null || m < 0) continue;
      if (!best || m < best.mins) best = { item: it, mins: m };
    }
    return best;
  }, [items, now]);
  if (!next) return null;
  const soon = next.mins <= 180;
  const pct = soon ? Math.max(4, Math.round((1 - next.mins / 180) * 100)) : 0;
  return (
    <button
      type="button"
      onClick={() => revealRow(next.item.id)}
      data-testid="next-up"
      className="card-glow press group mt-5 block w-full overflow-hidden p-4 text-left md:p-5"
    >
      <span aria-hidden className="pointer-events-none absolute -right-16 -top-16 size-48 rounded-full bg-[radial-gradient(closest-side,var(--glow),transparent)] opacity-70" />
      <span className="relative flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 text-[11.5px] font-semibold uppercase tracking-[0.14em] text-muted">
          <span aria-hidden className="now-dot size-2 rounded-full bg-grad" />
          Next up
        </span>
        <span className="flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-1 text-[12.5px] font-semibold text-accent">
          <Clock3 aria-hidden className="size-3.5" />
          {relativeIn(next.mins)}
        </span>
      </span>
      <span className="relative mt-3 flex items-center gap-3.5">
        <span className="scale-[1.3] origin-left">
          <ItemTile item={next.item} />
        </span>
        <span className="ml-2 min-w-0 flex-1">
          <span className="font-display line-clamp-2 block text-[21px] font-semibold leading-tight tracking-[-0.02em] md:text-[24px]">{next.item.title}</span>
          <span className="mt-0.5 block text-[13.5px] text-muted">
            {kindLabel(next.item.kind)}
            {next.item.meta ? ` · ${next.item.meta}` : ""}
          </span>
        </span>
        <ArrowUpRight aria-hidden className="size-5 shrink-0 text-muted transition-transform duration-[var(--dur-base)] group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-accent" />
      </span>
      {soon && (
        <span aria-hidden className="relative mt-4 block h-1.5 overflow-hidden rounded-full bg-sunken">
          <span className="bg-grad block h-full rounded-full shadow-[0_0_12px_var(--glow)]" style={{ width: `${pct}%` }} />
        </span>
      )}
    </button>
  );
}

const HOUR_W = 76; // px per hour on the strip
const LANE_H = 52;
const PILL_W = 170;

function Timeline({ items, now }: { items: ItemOut[]; now: Date }) {
  const scroller = useRef<HTMLDivElement>(null);
  const today = istDayKey(now);
  const timed = useMemo(
    () =>
      items
        .filter((i) => i.due_at && !Number.isNaN(new Date(i.due_at).getTime()) && istDayKey(new Date(i.due_at)) === today)
        .map((i) => ({ item: i, h: istHourFloat(new Date(i.due_at!)) }))
        .sort((a, b) => a.h - b.h),
    [items, today],
  );
  const nowH = istHourFloat(now);
  const startH = Math.max(0, Math.floor(Math.min(8, nowH - 1, ...timed.map((t) => t.h))));
  const endH = Math.min(24, Math.ceil(Math.max(21, nowH + 1, ...timed.map((t) => t.h + 2))));
  const x = (h: number) => (h - startH) * HOUR_W + 12;
  // greedy lanes so pills never overlap
  const lanesEnd: number[] = [];
  const placed = timed.map((t) => {
    const left = x(t.h);
    let lane = lanesEnd.findIndex((end) => end <= left - 6);
    if (lane === -1) {
      lane = lanesEnd.length;
      lanesEnd.push(0);
    }
    lanesEnd[lane] = left + PILL_W;
    return { ...t, left, lane };
  });
  const lanes = Math.max(1, lanesEnd.length);
  const width = x(endH) + 12;

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollLeft = Math.max(0, x(nowH) - el.clientWidth / 3);
    // only on mount / when the day's range changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startH]);

  return (
    <section aria-labelledby="sec-day" className="mt-4">
      <div className="panel overflow-clip">
        <div className="flex items-center justify-between px-4 pb-1 pt-3.5">
          <h2 id="sec-day" className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.1em] text-muted">
            <span aria-hidden className="size-2 rounded-full bg-grad shadow-[0_0_10px_var(--glow)]" />
            Your day
          </h2>
          <span className="tabular text-[12.5px] text-muted">{timed.length ? plural(timed.length, "timed item") : "No timed items today"}</span>
        </div>
        <div ref={scroller} className="timeline-scroll" tabIndex={-1}>
          <div className="relative" style={{ width, height: 30 + lanes * LANE_H + 8 }}>
            {Array.from({ length: endH - startH + 1 }, (_, i) => {
              const h = startH + i;
              return (
                <div key={h} aria-hidden className="absolute bottom-0 top-0" style={{ left: x(h) }}>
                  <span className="tabular absolute top-1.5 -translate-x-1/2 text-[11px] font-medium text-muted">
                    {h === 0 || h === 24 ? "12a" : h < 12 ? `${h}a` : h === 12 ? "12p" : `${h - 12}p`}
                  </span>
                  <span className="absolute bottom-1 top-6 w-px bg-line" />
                </div>
              );
            })}
            <div aria-hidden className="absolute bottom-1 top-5 z-[2]" style={{ left: x(nowH) }}>
              <span className="now-dot absolute -left-[5px] top-0 size-[11px] rounded-full bg-grad" />
              <span className="absolute bottom-0 top-2 -left-px w-[2px] rounded-full bg-[linear-gradient(var(--accent-2),transparent)]" />
            </div>
            {placed.map(({ item, left, lane, h }) => (
              <button
                key={item.id}
                type="button"
                onClick={() => revealRow(item.id)}
                className="timeline-pill z-[3]"
                data-past={h < nowH || undefined}
                style={{ left, top: 28 + lane * LANE_H, width: PILL_W }}
                aria-label={`${item.title}, ${istClock(new Date(item.due_at!))}`}
              >
                <span className="scale-[0.85]">
                  <ItemTile item={item} />
                </span>
                <span className="min-w-0 flex-1 truncate">
                  <span className="block truncate text-[13px] font-semibold leading-tight">{item.title}</span>
                  <span className="tabular block text-[11px] leading-tight text-muted">{istClock(new Date(item.due_at!))}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function TodayInner() {
  const openId = useSearchParams().get("open");
  const [data, setData] = useState<TodayOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const now = useNow(30_000);
  const toast = useToast();

  const load = useCallback(
    async (refresh = false) => {
      setError(null);
      if (refresh) setRefreshing(true);
      try {
        setData(refresh ? await api.post<TodayOut>("/api/today/refresh") : await api.get<TodayOut>("/api/today"));
        if (refresh) toast({ text: "Refreshed", tone: "success", seconds: 2 });
      } catch (e) {
        setError(errorText(e));
      } finally {
        setRefreshing(false);
      }
    },
    [toast],
  );

  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  const sections = (data?.sections ?? []).filter((s) => s.items.length > 0 || s.key === "today");
  const total = sections.reduce((n, s) => n + s.items.length, 0);
  const allItems = useMemo(() => (data?.sections ?? []).flatMap((s) => s.items), [data]);
  let laterAnchorUsed = false;

  return (
    <>
      <div className="sticky-glass sticky top-0 z-20 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <div className="stagger">
        <Hero data={data} now={now} onRefresh={() => void load(true)} refreshing={refreshing} />
        {data && now && total > 0 && (
          <div style={{ "--i": 1 } as React.CSSProperties}>
            <NextUp items={allItems} now={now} />
            <Timeline items={allItems} now={now} />
          </div>
        )}
        {error && (
          <div className="list-plain mt-6" style={{ "--i": 1 } as React.CSSProperties}>
            <ErrorLine text={error} onRetry={() => void load()} />
          </div>
        )}
        {!data && !error && (
          <div style={{ "--i": 1 } as React.CSSProperties}>
            <div className="skeleton mt-5 h-[132px] rounded-[var(--radius-lg)]" />
            <SectionHeading>Today</SectionHeading>
            <div className="list-plain">
              <SkeletonRows count={5} />
            </div>
          </div>
        )}
        {data && total === 0 && (
          <div className="list-plain mt-6" style={{ "--i": 1 } as React.CSSProperties}>
            <EmptyState text="Nothing due today." chip="what's due this week" onChip={() => runCommand("what's due this week")} />
          </div>
        )}
        {data &&
          total > 0 &&
          sections.map((s, i) => {
            const isLater = s.key !== "overdue" && s.key !== "today";
            const anchor = isLater && !laterAnchorUsed ? "sec-later" : `sec-${s.key}`;
            if (isLater) laterAnchorUsed = true;
            return (
              <section key={s.key} aria-labelledby={`h-${s.key}`} id={anchor} className="scroll-mt-24" style={{ "--i": i + 2 } as React.CSSProperties}>
                <SectionHeading tone={s.tone} count={s.items.length}>
                  <span id={`h-${s.key}`}>{s.title}</span>
                </SectionHeading>
                <div className="list-plain">
                  <ItemList items={s.items} openId={openId} emptyText="Nothing else today." label={s.title} onRestored={() => void load()} />
                </div>
              </section>
            );
          })}
        {data?.synced_at && (
          <p className="flex items-center gap-2 px-1 pt-8 text-[12px] text-muted" style={{ "--i": sections.length + 2 } as React.CSSProperties}>
            <span aria-hidden className="size-1.5 rounded-full bg-success shadow-[0_0_8px_var(--success)]" />
            Synced {fmtIst(data.synced_at)} IST
          </p>
        )}
      </div>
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
