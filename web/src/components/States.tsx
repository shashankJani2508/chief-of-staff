"use client";
/** Loading, error, empty and offline lines. Never a blank screen; always one calm line. */
import { useEffect, useState } from "react";
import { RotateCw, WifiOff } from "lucide-react";

export function SkeletonRows({ count = 4 }: { count?: number }) {
  return (
    <ul aria-busy="true" aria-label="Loading" data-testid="skeleton">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="flex min-h-[var(--row-min)] items-center gap-3 px-3">
          <span className="skeleton size-[18px]" />
          <span className="skeleton h-3.5 flex-1" style={{ maxWidth: `${60 + ((i * 17) % 30)}%` }} />
          <span className="skeleton h-3 w-14" />
        </li>
      ))}
    </ul>
  );
}

export function ErrorLine({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex min-h-[var(--row-min)] items-center gap-2 px-3 text-sm text-danger">
      <span className="min-w-0 flex-1">{text}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex min-h-11 items-center gap-1 rounded-[var(--radius-sm)] px-3 text-text hover:bg-sunken"
        >
          <RotateCw aria-hidden className="size-4" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyLine({ text }: { text: string }) {
  return <p className="flex min-h-[var(--row-min)] items-center px-3 text-sm text-muted">{text}</p>;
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
    <p role="status" className="flex items-center gap-2 px-4 py-1 text-[13px] text-warning">
      <WifiOff aria-hidden className="size-3.5" /> Offline
    </p>
  );
}

export function SectionHeading({ children, tone }: { children: React.ReactNode; tone?: "default" | "warning" }) {
  return (
    <h2 className={`px-3 pb-1 pt-5 text-[12px] font-semibold uppercase tracking-wide ${tone === "warning" ? "text-warning" : "text-muted"}`}>
      {children}
    </h2>
  );
}
