"use client";
/**
 * Courses: Term chips (default = the term with the soonest upcoming lecture, else the latest), a
 * grid of course cards (title, professor, counts, next lecture) and an "Unsorted lectures" row.
 */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronRight, Inbox } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { CourseCard, CoursesResponse } from "@/lib/types";
import { plural, tileTone } from "@/lib/ui";
import { Avatar, defaultTerm } from "@/components/courses/shared";
import { CommandBox } from "@/components/CommandBox";
import { CommandCtx } from "@/components/CommandContext";
import { EmptyState, ErrorLine, PageHeader, Panel, SectionHeading, Segmented } from "@/components/States";

function CourseTile({ course }: { course: CourseCard }) {
  const tone = tileTone(course.name);
  return (
    <Link
      href={`/courses/${course.id}`}
      data-src-card={tone}
      data-testid="course-card"
      data-kind={course.kind}
      className="course-card group flex h-full min-h-[168px] w-full flex-col justify-between gap-4 p-4 text-left focus-visible:outline-offset-2"
    >
      <span className="block min-w-0">
        <span className="mb-2.5 flex items-center justify-between gap-2">
          <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-[0.08em] ${course.kind === "core" ? "border-[color-mix(in_oklab,var(--accent)_40%,transparent)] bg-accent-soft text-accent" : "border-line text-muted"}`}>
            {course.kind === "core" ? "Core" : "Other"}
          </span>
          <ChevronRight aria-hidden className="size-4 text-muted transition-transform duration-[var(--dur-base)] group-hover:translate-x-1 group-hover:text-text" />
        </span>
        <span className="font-display line-clamp-2 block text-[19px] font-semibold leading-snug tracking-[-0.015em]">{course.name}</span>
        {course.instructor && (
          <span className="mt-2 flex items-center gap-2 text-[13.5px] text-muted">
            <Avatar name={course.instructor} />
            <span className="min-w-0 truncate">{course.instructor}</span>
          </span>
        )}
      </span>
      <span className="block">
        <span className="flex flex-wrap gap-1.5 text-[12px] font-medium">
          {[plural(course.lectures, "lecture"), plural(course.materials, "material"), plural(course.summaries, "summary", "summaries")].map((c) => (
            <span key={c} className="tabular rounded-full border border-line bg-sunken px-2.5 py-0.5 text-muted">
              {c}
            </span>
          ))}
        </span>
        {course.next_lecture && <span className="mt-2.5 block truncate text-[13px] font-medium text-accent">Next: {course.next_lecture.label}</span>}
      </span>
    </Link>
  );
}

export default function CoursesPage() {
  const [data, setData] = useState<CoursesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [term, setTerm] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      setData(await api.get<CoursesResponse>("/api/courses"));
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void load());
  }, []);

  const terms = useMemo(() => data?.terms ?? [], [data]);
  const initial = useMemo(() => defaultTerm(terms), [terms]);
  const current = terms.find((t) => t.term === (term ?? initial)) ?? terms[terms.length - 1];
  const unsorted = data?.unsorted.count ?? 0;

  return (
    <CommandCtx.Provider value={{ tab: "courses" }}>
      <div className="sticky-glass sticky top-0 z-30 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader
        title="Courses"
        eyebrow="Nexus · lectures & summaries"
        context={data ? <span>{plural(terms.reduce((n, t) => n + t.courses.length, 0), "course")}</span> : null}
      />
      {error && (
        <Panel className="mt-4">
          <ErrorLine text={error} onRetry={() => void load()} />
        </Panel>
      )}
      {!data && !error && (
        <div className="mt-6" aria-busy="true" data-testid="skeleton">
          <div className="skeleton mb-5 h-12 w-72 max-w-full rounded-full" />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="skeleton h-[168px] rounded-[var(--radius-lg)]" />
            ))}
          </div>
        </div>
      )}
      {data && terms.length === 0 && (
        <Panel className="mt-6">
          <EmptyState text="No courses yet." />
        </Panel>
      )}
      {data && terms.length > 0 && current && (
        <>
          {terms.length > 1 && (
            <div className="mt-5 max-w-full overflow-x-auto pb-1">
              <Segmented label="Term" value={current.term} onChange={(v) => setTerm(v)} options={terms.map((t) => ({ value: t.term, label: t.term }))} />
            </div>
          )}
          <section aria-label={current.term}>
            <SectionHeading count={current.courses.length}>{current.term}</SectionHeading>
            <ul className="stagger grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {current.courses.map((c, i) => (
                <li key={c.id} className="min-w-0" style={{ "--i": i } as React.CSSProperties}>
                  <CourseTile course={c} />
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
      {unsorted > 0 && (
        <Panel className="mt-6">
          <Link href="/courses/unsorted" className="row-hit flex min-h-[64px] items-center gap-3.5 px-4 focus-visible:outline-offset-[-2px]">
            <span aria-hidden className="src-tile size-10 rounded-[13px]" data-src="granola">
              <Inbox className="size-[18px]" />
            </span>
            <span className="font-display min-w-0 flex-1 truncate text-[16px] font-semibold">Unsorted lectures ({unsorted})</span>
            <ChevronRight aria-hidden className="size-4 text-faint" />
          </Link>
        </Panel>
      )}
    </CommandCtx.Provider>
  );
}
