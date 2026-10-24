"use client";
/**
 * One quiet toast at a time (Undo after delete, short confirmations). It is announced politely to
 * screen readers and disappears after `seconds`; tapping Undo runs the callback first. A thin bar
 * drains over the toast's lifetime so the Undo window is visible (static under reduced motion).
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Trash2 } from "lucide-react";

interface ToastSpec {
  text: string;
  undo?: () => void | Promise<void>;
  seconds?: number;
}

const ToastCtx = createContext<(t: ToastSpec) => void>(() => {});

export function useToast() {
  return useContext(ToastCtx);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<(ToastSpec & { id: number }) | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const show = useCallback((t: ToastSpec) => {
    if (timer.current) clearTimeout(timer.current);
    const id = Date.now();
    setToast({ ...t, id });
    timer.current = setTimeout(() => setToast((cur) => (cur?.id === id ? null : cur)), (t.seconds ?? 5) * 1000);
  }, []);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const seconds = toast?.seconds ?? 5;

  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 z-50 flex justify-center px-4 bottom-[calc(var(--tabbar-h)+env(safe-area-inset-bottom)+12px)] md:bottom-6 md:left-[var(--sidebar-w)]"
      >
        {toast && (
          <div
            key={toast.id}
            data-testid="toast"
            className="animate-rise pointer-events-auto relative flex min-h-12 max-w-md items-center gap-3 overflow-hidden rounded-full bg-ink py-1 pl-4 pr-1.5 text-sm text-ink-contrast shadow-[var(--shadow-2)]"
          >
            {toast.undo ? (
              <Trash2 aria-hidden className="size-4 shrink-0 opacity-70" />
            ) : (
              <Check aria-hidden className="size-4 shrink-0 opacity-70" />
            )}
            <span className="truncate pr-2">{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                className="min-h-11 min-w-11 rounded-full px-4 font-semibold text-ink-contrast ring-1 ring-inset ring-current/25 transition-colors hover:bg-ink-contrast/10"
                onClick={async () => {
                  const fn = toast.undo;
                  setToast(null);
                  await fn?.();
                }}
              >
                Undo
              </button>
            )}
            {toast.undo && (
              <span
                aria-hidden
                className="absolute inset-x-0 bottom-0 h-[2px] origin-left bg-ink-contrast/40"
                style={{ animation: `drain ${seconds}s linear forwards` }}
              />
            )}
          </div>
        )}
      </div>
    </ToastCtx.Provider>
  );
}
