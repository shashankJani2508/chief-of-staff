"use client";
/**
 * One quiet toast at a time (Undo after delete, short confirmations). It is announced politely to
 * screen readers and disappears after `seconds`; tapping Undo runs the callback first.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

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

  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 z-50 flex justify-center px-4 bottom-[calc(var(--tabbar-h)+env(safe-area-inset-bottom)+12px)] md:bottom-6"
      >
        {toast && (
          <div
            data-testid="toast"
            className="animate-rise pointer-events-auto flex min-h-11 max-w-md items-center gap-3 rounded-[var(--radius-md)] bg-text py-1 pl-4 pr-1 text-sm text-surface shadow-[var(--shadow-2)]"
          >
            <span className="truncate">{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                className="min-h-11 min-w-11 rounded-[var(--radius-sm)] px-3 font-semibold text-surface underline-offset-2 hover:underline"
                onClick={async () => {
                  const fn = toast.undo;
                  setToast(null);
                  await fn?.();
                }}
              >
                Undo
              </button>
            )}
          </div>
        )}
      </div>
    </ToastCtx.Provider>
  );
}
