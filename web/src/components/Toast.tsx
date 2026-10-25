"use client";
/**
 * One toast at a time (Undo after delete, success confirmations, errors). It is announced politely to
 * screen readers and disappears after `seconds`; tapping Undo runs the callback first. A glowing
 * gradient bar drains over the toast's lifetime so the Undo window is visible (static under reduced motion).
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertCircle, Check, Trash2 } from "lucide-react";

export interface ToastSpec {
  text: string;
  undo?: () => void | Promise<void>;
  seconds?: number;
  tone?: "success" | "error" | "info";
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
  const tone = toast?.undo ? "info" : (toast?.tone ?? (toast && /^could not|failed/i.test(toast.text) ? "error" : "success"));

  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 z-50 flex justify-center px-4 bottom-[calc(var(--tabbar-h)+var(--dock-gap)*2+env(safe-area-inset-bottom)+8px)] md:bottom-6 md:left-[var(--sidebar-w)]"
      >
        {toast && (
          <div
            key={toast.id}
            data-testid="toast"
            data-tone={tone}
            className="toast-glass toast-pop pointer-events-auto relative flex min-h-[52px] max-w-md items-center gap-3 overflow-hidden rounded-full py-1 pl-2 pr-1.5 text-sm text-ink-contrast"
          >
            <span
              aria-hidden
              className={`flex size-8 shrink-0 items-center justify-center rounded-full ${tone === "success" ? "bg-[#16a34a] shadow-[0_0_16px_rgb(74_222_128/0.7)]" : tone === "error" ? "bg-[#e11d48] shadow-[0_0_16px_rgb(244_63_94/0.7)]" : "bg-grad shadow-[0_0_16px_var(--glow)]"}`}
            >
              {toast.undo ? (
                <Trash2 className="size-4 text-white" />
              ) : tone === "error" ? (
                <AlertCircle className="size-4 text-white" />
              ) : (
                <Check className="size-4 text-white" strokeWidth={2.6} />
              )}
            </span>
            <span className="truncate pr-2 font-medium">{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                className="min-h-11 min-w-11 rounded-full bg-white/10 px-4 font-semibold text-ink-contrast ring-1 ring-inset ring-white/25 transition-[background-color,transform] hover:bg-white/20 active:scale-95"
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
                className="drain-bar absolute inset-x-0 bottom-0 h-[3px] origin-left"
                style={{ animation: `drain ${seconds}s linear forwards` }}
              />
            )}
          </div>
        )}
      </div>
    </ToastCtx.Provider>
  );
}
