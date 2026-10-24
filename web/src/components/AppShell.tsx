"use client";
/**
 * The quiet shell: an elevated left sidebar at >= 768px, a bottom tab bar below that, Settings as an
 * icon. It also guards auth: GET /api/auth/me, and anyone not signed in goes to /login.
 */
import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookOpen, CalendarDays, Search, Settings, Wrench, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { Brand } from "./Brand";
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
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-[var(--radius-sm)] focus:bg-raised focus:p-3 focus:shadow-[var(--shadow-2)]"
        >
          Skip to content
        </a>
        <div className="md:flex md:min-h-dvh">
          <nav
            aria-label="Main"
            className="hidden md:sticky md:top-0 md:flex md:h-dvh md:w-[var(--sidebar-w)] md:shrink-0 md:flex-col md:border-r md:border-line md:bg-nav md:px-3 md:pb-4 md:pt-5"
            data-testid="sidebar"
          >
            <Link href="/today" aria-label="Chief of Staff, Today" className="mb-6 flex min-h-11 items-center rounded-[var(--radius-sm)] px-2.5">
              <Brand />
            </Link>
            <ul className="space-y-0.5">
              {TABS.map((t) => (
                <li key={t.href}>
                  <NavLink {...t} active={tab === t.tab} variant="side" />
                </li>
              ))}
            </ul>
            <div className="mt-auto border-t border-line pt-3">
              <NavLink href="/settings" label="Settings" icon={Settings} tab="settings" active={tab === "settings"} variant="side" />
            </div>
          </nav>

          <div className="min-w-0 flex-1">
            <header className="pt-safe flex items-center justify-between pl-4 pr-1.5 pt-1 md:hidden">
              <Link href="/today" aria-label="Chief of Staff, Today" className="flex min-h-11 items-center">
                <Brand size={28} />
              </Link>
              <Link
                href="/settings"
                aria-label="Settings"
                aria-current={tab === "settings" ? "page" : undefined}
                className={`flex size-11 items-center justify-center rounded-full transition-colors ${tab === "settings" ? "bg-accent-soft text-accent" : "text-muted hover:bg-sunken hover:text-text"}`}
              >
                <Settings aria-hidden className="size-5" />
              </Link>
            </header>
            <OfflineLine />
            <main
              id="main"
              className="mx-auto w-full max-w-[var(--content-w)] px-4 pb-[calc(var(--tabbar-h)+env(safe-area-inset-bottom)+28px)] md:px-10 md:pb-16 md:pt-8"
            >
              {auth === "ok" ? (
                children
              ) : auth === "error" ? (
                <ErrorLine text="Could not reach the server." onRetry={() => { setAuth("checking"); setAttempt((a) => a + 1); }} />
              ) : (
                <div className="pt-2">
                  <div className="skeleton mb-8 h-[52px] w-full rounded-[var(--radius-lg)]" />
                  <div className="skeleton mb-2 h-8 w-40" />
                  <div className="skeleton mb-8 h-4 w-56" />
                  <SkeletonRows count={5} />
                </div>
              )}
            </main>
          </div>
        </div>

        <nav
          aria-label="Tabs"
          data-testid="tabbar"
          className="pb-safe fixed inset-x-0 bottom-0 z-40 border-t border-line bg-nav md:hidden"
        >
          <ul className="mx-auto grid h-[var(--tabbar-h)] max-w-md grid-cols-4 px-1">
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
        className={`group flex min-h-11 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium tracking-[0.01em] ${active ? "text-text" : "text-muted"}`}
      >
        <span
          className={`flex h-7 w-14 items-center justify-center rounded-full transition-colors duration-[var(--dur-base)] ${active ? "bg-accent-soft text-accent" : "group-active:bg-sunken"}`}
        >
          <Icon aria-hidden className="size-[19px]" strokeWidth={active ? 2.2 : 1.8} />
        </span>
        {label}
      </Link>
    );
  }
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`relative flex min-h-11 items-center gap-3 rounded-[var(--radius-sm)] px-3 text-[14px] transition-colors duration-[var(--dur-fast)] ${active ? "bg-accent-soft font-medium text-text" : "text-muted hover:bg-sunken hover:text-text"}`}
    >
      {active && <span aria-hidden className="absolute -left-3 top-2 bottom-2 w-[3px] rounded-r-full bg-accent" />}
      <Icon aria-hidden className={`size-[18px] ${active ? "text-accent" : ""}`} strokeWidth={active ? 2.2 : 1.8} />
      {label}
    </Link>
  );
}
