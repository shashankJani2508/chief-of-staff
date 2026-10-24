"use client";
/** Loading, error, empty and offline states, plus the section heading. Never a blank screen. */
import { useEffect, useState, type ReactNode } from "react";
import { AlertCircle, RotateCw, WifiOff } from "lucide-react";

export function SkeletonRows({ count = 4 }: { count?: number }) {
  return (
    <ul aria-busy="true" aria-label="Loading" data-testid="skeleton" className="py-1">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="flex min-h-[var(--row-min)] items-center gap-3 px-3.5">
          <span className="skeleton size-[30px] shrink-0 rounded-[9px]" />
          <span className="skeleton h-3.5 flex-1" style={{ maxWidth: `${52 + ((i * 17) % 34)}%`, animationDelay: `${i * 80}ms` }} />
          <span className="skeleton ml-auto h-3 w-12" style={{ animationDelay: `${i * 80}ms` }} />
        </li>
      ))}
    </ul>
  );
}

export function ErrorLine({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex min-h-[var(--row-min)] items-center gap-3 px-3.5 text-sm text-danger">
      <AlertCircle aria-hidden className="size-4 shrink-0" />
      <span className="min-w-0 flex-1">{text}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-3.5 font-medium text-text hover:bg-sunken"
        >
          <RotateCw aria-hidden className="size-4" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyLine({ text }: { text: string }) {
  return <p className="flex min-h-[var(--row-min)] items-center px-4 text-sm text-muted">{text}</p>;
}

/** A calm empty state: one line, and at most one suggestion chip. */
export function EmptyState({ text, chip, onChip, icon }: { text: string; chip?: string; onChip?: () => void; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-10 text-center" data-testid="empty-state">
      {icon && (
        <span aria-hidden className="flex size-11 items-center justify-center rounded-full bg-sunken text-muted">
          {icon}
        </span>
      )}
      <p className="font-display text-[21px] leading-tight text-text">{text}</p>
      {chip && onChip && (
        <button type="button" className="chip" onClick={onChip}>
          {chip}
        </button>
      )}
    </div>
  );
}

export function OfflineLine() {
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  if (!offline) return null;
  return (
    <p role="status" className="mx-4 mt-2 flex items-center gap-2 rounded-full bg-warning-soft px-3 py-1.5 text-[13px] text-warning md:mx-10">
      <WifiOff aria-hidden className="size-3.5" /> Offline. Showing what is already on screen.
    </p>
  );
}

export function SectionHeading({
  children,
  tone,
  count,
  action,
}: {
  children: ReactNode;
  tone?: "default" | "warning";
  count?: number;
  action?: ReactNode;
}) {
  const warn = tone === "warning";
  return (
    <div className="flex min-h-11 items-end justify-between gap-2 px-1 pb-2 pt-6">
      <h2 className={`flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.09em] ${warn ? "text-warning" : "text-muted"}`}>
        {warn && <span aria-hidden className="size-1.5 rounded-full bg-warning" />}
        {children}
        {typeof count === "number" && (
          <span
            className={`tabular rounded-full px-1.5 py-px text-[11px] font-semibold tracking-normal ${warn ? "bg-warning-soft text-warning" : "bg-sunken text-muted"}`}
          >
            {count}
          </span>
        )}
      </h2>
      {action}
    </div>
  );
}

/** The one grouped container (sections, settings groups). */
export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`panel overflow-hidden ${className}`}>{children}</div>;
}

/** Page title (serif) with an optional one-line context and a trailing control. */
export function PageHeader({ title, context, action }: { title: ReactNode; context?: ReactNode; action?: ReactNode }) {
  return (
    <header className="px-1 pb-2 pt-7 md:pt-10">
      <div className="flex items-center justify-between gap-2">
        <h1 className="font-display text-[32px] font-normal leading-[1.1] tracking-[-0.012em] md:text-[38px]">{title}</h1>
        {action}
      </div>
      {context && <div className="mt-1 flex min-h-6 flex-wrap items-center gap-x-2 gap-y-1 text-[14.5px] text-muted">{context}</div>}
    </header>
  );
}
