"use client";
/** Loading, error, empty and offline states, plus the section heading. Never a blank screen. */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { AlertCircle, RotateCw, WifiOff } from "lucide-react";

export function SkeletonRows({ count = 4 }: { count?: number }) {
  return (
    <ul aria-busy="true" aria-label="Loading" data-testid="skeleton" className="py-1">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="flex min-h-[var(--row-min)] items-center gap-3 px-3.5">
          <span className="skeleton size-8 shrink-0 rounded-[10px]" />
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
          className="btn"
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
    <div className="flex flex-col items-center gap-3.5 px-6 py-12 text-center" data-testid="empty-state">
      {icon && (
        <span aria-hidden className="bg-grad flex size-12 items-center justify-center rounded-2xl text-white shadow-[0_12px_30px_-10px_var(--glow)]">
          {icon}
        </span>
      )}
      <p className="font-display text-[24px] leading-tight text-text">{text}</p>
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
    <p role="status" className="mx-4 mt-2 flex items-center gap-2 rounded-full border border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-warning-soft px-3 py-1.5 text-[13px] font-medium text-warning backdrop-blur-xl md:mx-10">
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
    <div className="flex min-h-11 items-end justify-between gap-2 px-1 pb-2.5 pt-7">
      <h2 className={`flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.1em] ${warn ? "text-warning" : "text-muted"}`}>
        <span aria-hidden className={`size-2 rounded-full ${warn ? "bg-warning shadow-[0_0_10px_var(--warning)]" : "bg-grad shadow-[0_0_10px_var(--glow)]"}`} />
        {children}
        {typeof count === "number" && (
          <span
            className={`tabular rounded-full px-2 py-px text-[11px] font-semibold tracking-normal ${warn ? "bg-warning-soft text-warning" : "bg-accent-soft text-accent"}`}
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
  return <div className={`panel overflow-clip ${className}`}>{children}</div>;
}

/** Page title (display, gradient) with an optional eyebrow, one-line context and a trailing control. */
export function PageHeader({ title, context, action, eyebrow }: { title: ReactNode; context?: ReactNode; action?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <header className="px-1 pb-2 pt-7 md:pt-10">
      {eyebrow && <p className="mb-1.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-muted">{eyebrow}</p>}
      <div className="flex items-center justify-between gap-2">
        <h1 className="font-display text-[44px] font-bold leading-[1] tracking-[-0.04em] md:text-[60px]">
          <span className="text-grad">{title}</span>
        </h1>
        {action}
      </div>
      {context && <div className="mt-2 flex min-h-6 flex-wrap items-center gap-x-2 gap-y-1 text-[14.5px] text-muted">{context}</div>}
    </header>
  );
}

/**
 * Segmented control with a springy sliding gradient bubble (measured, so segments size to their
 * labels). Buttons use aria-pressed (it filters a view; it does not swap panels). Counts optional.
 */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
  className = "",
  tabs,
}: {
  options: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  className?: string;
  /** Tab semantics (role=tablist, arrow keys, aria-selected); `tabs` is the id prefix of tab + panel ids. */
  tabs?: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const [bubble, setBubble] = useState<{ x: number; w: number } | null>(null);
  const idx = Math.max(0, options.findIndex((o) => o.value === value));
  const key = options.map((o) => `${o.value}:${o.count ?? ""}`).join("|");
  useLayoutEffect(() => {
    const el = refs.current[idx];
    if (el) setBubble({ x: el.offsetLeft, w: el.offsetWidth });
  }, [idx, key]);
  return (
    <div
      role={tabs ? "tablist" : "group"}
      aria-label={label}
      className={`segmented ${className}`}
      onKeyDown={
        tabs
          ? (e) => {
              const last = options.length - 1;
              const k = e.key;
              const next = k === "ArrowRight" ? Math.min(last, idx + 1) : k === "ArrowLeft" ? Math.max(0, idx - 1) : k === "Home" ? 0 : k === "End" ? last : -1;
              if (next < 0) return;
              e.preventDefault();
              onChange(options[next].value);
              refs.current[next]?.focus();
            }
          : undefined
      }
    >
      {bubble && <span aria-hidden className="segmented-bubble" style={{ width: bubble.w, transform: `translateX(${bubble.x - 4}px)` }} />}
      {options.map((o, i) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            {...(tabs
              ? { role: "tab", id: `${tabs}-tab-${o.value}`, "aria-selected": on, "aria-controls": `${tabs}-panel`, tabIndex: on ? 0 : -1 }
              : { "aria-pressed": on })}
            onClick={() => onChange(o.value)}
            className={`relative z-[1] flex min-h-11 shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-3.5 text-[13.5px] font-semibold transition-colors duration-[var(--dur-base)] active:scale-95 ${on ? "text-white" : "text-muted hover:text-text"} ${!bubble && on ? "bg-grad-strong" : ""}`}
          >
            {o.label}
            {typeof o.count === "number" && <span className={`tabular text-[11px] font-semibold ${on ? "text-white/90" : "text-muted"}`}>{o.count}</span>}
          </button>
        );
      })}
    </div>
  );
}
