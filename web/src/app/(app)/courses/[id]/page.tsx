"use client";
/**
 * One course: header (title, professor + LinkedIn, term, dates) and a single Lecture view (no tab bar).
 * Lectures: "Next up" card, then later upcoming ones, then past newest first. Each is a one-line row
 * whose closed description holds Nexus notes, recording, files, materials and the Circleback summary.
 */
import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ExternalLink } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { CourseDetail, ItemOut, Lecture } from "@/lib/types";
import { plural } from "@/lib/ui";
import { useNow } from "@/lib/hooks";
import { CommandBox } from "@/components/CommandBox";
import { CommandCtx } from "@/components/CommandContext";
import { ItemRow } from "@/components/ItemRow";
import { PackSection } from "@/components/ResultView";
import { EmptyState, ErrorLine, Panel, SectionHeading } from "@/components/States";
import { Avatar } from "@/components/courses/shared";
import { LectureBody } from "@/components/courses/LectureBody";
import { safeUrl } from "@/components/courses/SafeMarkdown";

function lectureItem(l: Lecture): ItemOut {
  const date = l.label.split(" · ")[0];
  const meta = l.status === "cancelled" ? "Cancelled" : l.summary ? "Summary" : l.status === "upcoming" ? "Upcoming" : null;
  return {
    id: `lec-${l.id}`,
    kind: l.summary ? "meeting" : "event",
    title: l.number ? `Lecture ${l.number} · ${date}` : `${l.title} · ${date}`,
    meta,
    due_at: l.status === "upcoming" ? l.starts_at : null,
  };
}

const DATE = new Intl.DateTimeFormat("en-IN", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
function dateRange(a: string | null, b: string | null): string | null {
  const f = (s: string | null) => (s ? DATE.format(new Date(`${s}T00:00:00Z`)) : null);
  const x = f(a);
  const y = f(b);
  return x && y ? `${x} – ${y}` : (x ?? y);
}

function LectureRows({ lectures, label }: { lectures: Lecture[]; label: string }) {
  return (
    <ul aria-label={label} className="rows">
      {lectures.map((l) => (
        <ItemRow key={l.id} item={lectureItem(l)} body={<LectureBody lecture={l} />} />
      ))}
    </ul>
  );
}

export default function CoursePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [data, setData] = useState<CourseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      setData(await api.get<CourseDetail>(`/api/courses/${encodeURIComponent(id)}`));
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void load());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const c = data?.course;
  const lectures = data?.lectures ?? [];
  const now = useNow(60_000)?.getTime() ?? 0;
  const courseWide = (data?.course_wide ?? []).filter((s) => s.items.length > 0);
  const isFuture = (l: Lecture) => l.status === "upcoming" || (l.status === "cancelled" && new Date(l.starts_at).getTime() >= now);
  const future = lectures.filter(isFuture);
  const nextUp = future.find((l) => l.status === "upcoming") ?? null;
  const later = future.filter((l) => l !== nextUp);
  const past = lectures.filter((l) => !isFuture(l)).reverse();
  const linkedin = safeUrl(c?.instructor_linkedin);
  const range = c ? dateRange(c.starts_on, c.ends_on) : null;

  return (
    <CommandCtx.Provider value={{ tab: "courses", course_id: id }}>
      <div className="sticky-glass sticky top-0 z-30 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <Link href="/courses" className="btn -ml-1 mt-3 pl-3">
        <ChevronLeft aria-hidden className="size-4" /> All courses
      </Link>
      {error && (
        <Panel className="mt-4">
          <ErrorLine text={error} onRetry={() => void load()} />
        </Panel>
      )}
      {!data && !error && (
        <div className="mt-6" aria-busy="true" data-testid="skeleton">
          <div className="skeleton mb-3 h-10 w-3/4" />
          <div className="skeleton mb-6 h-4 w-48" />
          <div className="skeleton mb-4 h-12 w-56 rounded-full" />
          <Panel>
            <div className="p-2">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="skeleton my-2 h-10 rounded-[14px]" />
              ))}
            </div>
          </Panel>
        </div>
      )}
      {data && c && (
        <>
          <header className="px-1 pb-1 pt-5 md:pt-7">
            <p className="mb-1.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-muted">
              {c.term} · {c.kind === "core" ? "Core" : "Other"}
            </p>
            <h1 className="font-display break-words text-[34px] font-bold leading-[1.05] tracking-[-0.035em] md:text-[48px]">
              <span className="text-grad">{c.name}</span>
            </h1>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[14.5px] text-muted">
              {c.instructor && (
                <span className="flex min-h-6 items-center gap-2">
                  <Avatar name={c.instructor} size={26} />
                  <span className="text-text">{c.instructor}</span>
                  {linkedin && (
                    <a
                      href={linkedin}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`${c.instructor} on LinkedIn`}
                      className="inline-flex min-h-11 items-center gap-1 rounded-full px-2 text-accent hover:bg-accent-soft"
                    >
                      LinkedIn <ExternalLink aria-hidden className="size-3.5" />
                    </a>
                  )}
                </span>
              )}
              {range && <span className="tabular">{range}</span>}
              <span className="tabular">
                {plural(c.lectures, "lecture")} · {plural(c.materials, "material")} · {plural(c.summaries, "summary", "summaries")}
              </span>
            </div>
          </header>
          <section aria-label="Lecture" data-testid="lecture-view">
            {lectures.length === 0 && (
              <Panel className="mt-4">
                <EmptyState text="No lectures yet." />
              </Panel>
            )}
            {nextUp && (
              <>
                <SectionHeading>Next up</SectionHeading>
                <div className="panel overflow-clip border-[color-mix(in_oklab,var(--accent)_45%,transparent)] shadow-[0_18px_44px_-22px_var(--glow)]" data-testid="next-up">
                  <LectureRows lectures={[nextUp]} label="Next lecture" />
                </div>
              </>
            )}
            {later.length > 0 && (
              <>
                <SectionHeading count={later.length}>Upcoming</SectionHeading>
                <Panel>
                  <LectureRows lectures={later} label="Upcoming lectures" />
                </Panel>
              </>
            )}
            {past.length > 0 && (
              <>
                <SectionHeading count={past.length}>Past</SectionHeading>
                <Panel>
                  <LectureRows lectures={past} label="Past lectures" />
                </Panel>
              </>
            )}
            {courseWide.length > 0 && (
              <>
                <SectionHeading>Course-wide</SectionHeading>
                <Panel>
                  {courseWide.map((s) => (
                    <PackSection key={s.key} section={s} />
                  ))}
                </Panel>
              </>
            )}
          </section>
        </>
      )}
    </CommandCtx.Provider>
  );
}
