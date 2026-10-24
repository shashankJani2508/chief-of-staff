"use client";
/**
 * The quiet shell: left sidebar at >= 768px, bottom tab bar below that, Settings as an icon.
 * It also guards auth: GET /api/auth/me, and anyone not signed in goes to /login.
 */
import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookOpen, CalendarDays, Search, Settings, Wrench, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { CommandCtx } from "./CommandContext";
import { ErrorLine, OfflineLine, SkeletonRows } from "./States";
import { ToastProvider } from "./Toast";

const TABS: { href: string; label: string; icon: LucideIcon; tab: string }[] = [
  { href: "/today", label: "Today", icon: CalendarDays, tab: "today" },
  { href: "/find", label: "Find", icon: Search, tab: "find" },
  { href: "/revise", label: "Revise", icon: BookOpen, tab: "revise" },
  { href: "/tools", label: "Tools", icon: Wrench, tab: "tools" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/today";
  const router = useRouter();
  const [auth, setAuth] = useState<"checking" | "ok" | "error">("checking");
  const [attempt, setAttempt] = useState(0);
  const tab = pathname.split("/")[1] || "today";

  useEffect(() => {
    let alive = true;
    api
      .get<Me>("/api/auth/me")
      .then((me) => {
        if (!alive) return;
        if (me.signed_in) setAuth("ok");
        else router.replace("/login");
      })
      .catch((e: { status?: number }) => {
        if (!alive) return;
        if (e?.status === 401 || e?.status === 403) router.replace("/login");
        else setAuth("error");
      });
    return () => {
      alive = false;
    };
  }, [router, attempt]);

  return (
    <ToastProvider>
      <CommandCtx.Provider value={{ tab }}>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:bg-raised focus:p-3">
          Skip to content
        </a>
        <div className="md:flex md:min-h-dvh">
          <nav
            aria-label="Main"
            className="hidden md:sticky md:top-0 md:flex md:h-dvh md:w-56 md:shrink-0 md:flex-col md:border-r md:border-line md:px-3 md:py-4"
            data-testid="sidebar"
          >
            <p className="px-3 pb-4 text-sm font-semibold tracking-tight">Chief of Staff</p>
            <ul className="space-y-0.5">
              {TABS.map((t) => (
                <li key={t.href}>
                  <NavLink {...t} active={tab === t.tab} variant="side" />
                </li>
              ))}
            </ul>
            <div className="mt-auto">
              <NavLink href="/settings" label="Settings" icon={Settings} tab="settings" active={tab === "settings"} variant="side" />
            </div>
          </nav>

          <div className="min-w-0 flex-1">
            <header className="pt-safe flex items-center justify-between px-4 pt-2 md:hidden">
              <p className="text-sm font-semibold tracking-tight">Chief of Staff</p>
              <Link
                href="/settings"
                aria-label="Settings"
                aria-current={tab === "settings" ? "page" : undefined}
                className="flex size-11 items-center justify-center rounded-[var(--radius-sm)] text-muted hover:text-text"
              >
                <Settings aria-hidden className="size-5" />
              </Link>
            </header>
            <OfflineLine />
            <main
              id="main"
              className="mx-auto w-full max-w-3xl px-4 pb-[calc(var(--tabbar-h)+env(safe-area-inset-bottom)+24px)] md:px-8 md:pb-10 md:pt-6"
            >
              {auth === "ok" ? (
                children
              ) : auth === "error" ? (
                <ErrorLine text="Could not reach the server." onRetry={() => { setAuth("checking"); setAttempt((a) => a + 1); }} />
              ) : (
                <div className="pt-3">
                  <div className="skeleton mb-3 h-12 w-full" />
                  <SkeletonRows count={5} />
                </div>
              )}
            </main>
          </div>
        </div>

        <nav
          aria-label="Tabs"
          data-testid="tabbar"
          className="pb-safe fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface/95 backdrop-blur md:hidden"
        >
          <ul className="grid h-[var(--tabbar-h)] grid-cols-4">
            {TABS.map((t) => (
              <li key={t.href} className="flex">
                <NavLink {...t} active={tab === t.tab} variant="bottom" />
              </li>
            ))}
          </ul>
        </nav>
      </CommandCtx.Provider>
    </ToastProvider>
  );
}

function NavLink({
  href,
  label,
  icon: Icon,
  active,
  variant,
}: {
  href: string;
  label: string;
  icon: LucideIcon;
  tab: string;
  active: boolean;
  variant: "side" | "bottom";
}) {
  if (variant === "bottom") {
    return (
      <Link
        href={href}
        aria-current={active ? "page" : undefined}
        className={`flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] ${active ? "text-accent" : "text-muted"}`}
      >
        <Icon aria-hidden className="size-5" />
        {label}
      </Link>
    );
  }
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`flex min-h-11 items-center gap-3 rounded-[var(--radius-sm)] px-3 text-sm ${active ? "bg-accent-soft font-medium text-accent" : "text-muted hover:bg-sunken hover:text-text"}`}
    >
      <Icon aria-hidden className="size-[18px]" />
      {label}
    </Link>
  );
}
