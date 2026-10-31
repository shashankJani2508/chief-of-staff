"use client";
/**
 * The shell: a floating glass rail at >= 768px, a floating glass dock (with a sliding active bubble)
 * plus a command-palette button below that, Settings as an icon. Ctrl/Cmd+K opens the palette.
 * Pages fade/rise in on tab change. It also guards auth: GET /api/auth/me, and anyone not signed in
 * goes to /login.
 */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookOpen, CalendarDays, GraduationCap, Command, Search, Settings, Sparkles, Wrench, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { Brand } from "./Brand";
import { PALETTE_EVENT } from "./CommandBox";
import { CommandCtx } from "./CommandContext";
import { CommandPalette } from "./CommandPalette";
import { ErrorLine, OfflineLine, SkeletonRows } from "./States";
import { ToastProvider } from "./Toast";

const TABS: { href: string; label: string; icon: LucideIcon; tab: string }[] = [
  { href: "/today", label: "Today", icon: CalendarDays, tab: "today" },
  { href: "/courses", label: "Courses", icon: GraduationCap, tab: "courses" },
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
  const [palette, setPalette] = useState(false);
  const closePalette = useCallback(() => setPalette(false), []);
  const tabIndex = TABS.findIndex((t) => t.tab === tab);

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

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    const onOpen = () => setPalette(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(PALETTE_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(PALETTE_EVENT, onOpen);
    };
  }, []);

  return (
    <ToastProvider>
      <CommandCtx.Provider value={{ tab }}>
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-[var(--radius-sm)] focus:bg-solid focus:p-3 focus:shadow-[var(--shadow-2)]"
        >
          Skip to content
        </a>
        <div className="md:flex md:min-h-dvh">
          <nav
            aria-label="Main"
            className="rail hidden md:sticky md:top-3 md:m-3 md:mr-0 md:flex md:h-[calc(100dvh-24px)] md:w-[var(--sidebar-w)] md:shrink-0 md:flex-col md:rounded-[var(--radius-xl)] md:px-3 md:pb-3 md:pt-5"
            data-testid="sidebar"
          >
            <Link href="/today" aria-label="Chief of Staff, Today" className="mb-5 flex min-h-11 items-center rounded-[var(--radius-sm)] px-2">
              <Brand size={32} />
            </Link>
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="press mb-5 flex min-h-11 w-full items-center gap-2.5 rounded-[14px] border border-line bg-sunken px-3 text-left text-[13.5px] text-muted hover:border-[color-mix(in_oklab,var(--accent)_40%,transparent)] hover:text-text"
            >
              <Sparkles aria-hidden className="size-4 text-accent" />
              <span className="flex-1">Command palette</span>
              <span aria-hidden className="kbd">Ctrl K</span>
            </button>
            <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">Workspace</p>
            <ul className="space-y-1">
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
            <header className="pt-safe flex items-center justify-between pl-4 pr-2 pt-1.5 md:hidden">
              <Link href="/today" aria-label="Chief of Staff, Today" className="flex min-h-11 items-center">
                <Brand size={30} />
              </Link>
              <Link
                href="/settings"
                aria-label="Settings"
                aria-current={tab === "settings" ? "page" : undefined}
                className={`press flex size-11 items-center justify-center rounded-full border ${tab === "settings" ? "rail-active border-transparent text-accent" : "border-line bg-raised text-muted backdrop-blur-xl hover:text-text"}`}
              >
                <Settings aria-hidden className="size-5" />
              </Link>
            </header>
            <OfflineLine />
            <main
              id="main"
              className="mx-auto w-full max-w-[var(--content-w)] px-4 pb-[calc(var(--tabbar-h)+var(--dock-gap)*2+env(safe-area-inset-bottom)+32px)] md:px-10 md:pb-16 md:pt-8"
            >
              {auth === "ok" ? (
                <div key={pathname} className="page-enter">
                  {children}
                </div>
              ) : auth === "error" ? (
                <ErrorLine
                  text="Could not reach the server."
                  onRetry={() => {
                    setAuth("checking");
                    setAttempt((a) => a + 1);
                  }}
                />
              ) : (
                <div className="pt-2">
                  <div className="skeleton mb-8 h-[56px] w-full rounded-[var(--radius-lg)]" />
                  <div className="skeleton mb-3 h-12 w-48" />
                  <div className="skeleton mb-8 h-4 w-56" />
                  <SkeletonRows count={5} />
                </div>
              )}
            </main>
          </div>
        </div>

        <div className="pb-safe pointer-events-none fixed inset-x-0 bottom-0 z-40 md:hidden">
          <div className="mx-auto flex max-w-md items-end gap-2 px-3" style={{ marginBottom: "var(--dock-gap)" }}>
            <nav aria-label="Tabs" data-testid="tabbar" className="dock pointer-events-auto relative min-w-0 flex-1 rounded-full" style={{ "--dock-n": TABS.length } as React.CSSProperties}>
              <span
                aria-hidden
                className="dock-bubble"
                style={{ transform: `translateX(${Math.max(0, tabIndex) * 100}%)`, opacity: tabIndex < 0 ? 0 : 1 }}
              />
              <ul className="relative grid h-[var(--tabbar-h)] grid-cols-5 px-0">
                {TABS.map((t) => (
                  <li key={t.href} className="flex">
                    <NavLink {...t} active={tab === t.tab} variant="bottom" />
                  </li>
                ))}
              </ul>
            </nav>
            <button
              type="button"
              aria-label="Open command palette"
              data-testid="palette-fab"
              onClick={() => setPalette(true)}
              className="fab pointer-events-auto flex size-[var(--tabbar-h)] shrink-0 items-center justify-center rounded-full"
            >
              <Command aria-hidden className="size-6" strokeWidth={2.2} />
            </button>
          </div>
        </div>
        <CommandPalette open={palette} onClose={closePalette} tab={tab} />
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
        className={`flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 rounded-full text-[10px] font-semibold tracking-[0] transition-[color,transform] duration-[var(--dur-base)] active:scale-95 ${active ? "text-text" : "text-muted"}`}
      >
        <Icon
          aria-hidden
          className={`size-[21px] transition-transform duration-[var(--dur-spring)] ${active ? "-translate-y-px scale-110 text-accent drop-shadow-[0_0_8px_var(--glow)]" : ""}`}
          strokeWidth={active ? 2.3 : 1.9}
        />
        {label}
      </Link>
    );
  }
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`press relative flex min-h-11 items-center gap-3 rounded-[14px] px-2 text-[14.5px] ${active ? "rail-active font-semibold text-text" : "text-muted hover:bg-sunken hover:text-text"}`}
    >
      {active && <span aria-hidden className="rail-indicator absolute -left-3 bottom-2.5 top-2.5 w-[3px] rounded-r-full" />}
      <span
        aria-hidden
        className={`flex size-8 items-center justify-center rounded-[10px] transition-[background-color,box-shadow] duration-[var(--dur-base)] ${active ? "bg-grad text-white shadow-[0_6px_16px_-6px_var(--glow)]" : "bg-sunken"}`}
      >
        <Icon className="size-[16px]" strokeWidth={active ? 2.3 : 1.9} />
      </span>
      {label}
    </Link>
  );
}
