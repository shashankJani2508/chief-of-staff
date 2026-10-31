"use client";
/** Circleback meetings that matched no lecture. Pick a course and lecture, then Move. Delete hides (with Undo). */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { ItemOut, Lecture, Summary, UnsortedResponse } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { CommandCtx } from "@/components/CommandContext";
import { useDismissable } from "@/components/ItemList";
import { ItemRow } from "@/components/ItemRow";
import { EmptyState, ErrorLine, PageHeader, Panel, SkeletonRows } from "@/components/States";
import { useToast } from "@/components/Toast";
import { BODY_CLASS } from "@/components/courses/LectureBody";
import { SummaryView } from "@/components/courses/SummaryView";

function summaryItem(s: Summary): ItemOut {
  return {
    id: `sum-${s.document_id}`,
    kind: "meeting",
    title: s.title,
    meta: s.label,
    dismiss_url: s.dismiss_url,
    restore_url: s.dismiss_url ? s.dismiss_url.replace(/\/dismiss$/, "/restore") : null,
  };
}

function MovePicker({ summary, picker, onMoved }: { summary: Summary; picker: UnsortedResponse["picker"]; onMoved: () => void }) {
  const toast = useToast();
  const [courseId, setCourseId] = useState("");
  const [lectureId, setLectureId] = useState("");
  const [busy, setBusy] = useState(false);
  const course = picker.find((p) => String(p.course_id) === courseId);
  return (
    <form
      className="grid grid-cols-1 gap-3 min-[520px]:grid-cols-2"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!lectureId) return;
        setBusy(true);
        try {
          await api.post<Lecture>(`/api/courses/lectures/${encodeURIComponent(lectureId)}/summary`, { document_id: summary.document_id });
          toast({ text: "Moved to lecture", tone: "success" });
          onMoved();
        } catch (err) {
          toast({ text: `Could not move: ${errorText(err)}`, tone: "error" });
        } finally {
          setBusy(false);
        }
      }}
    >
      <label className="text-[12.5px] font-medium text-muted">
        Course
        <select
          className="field mt-1.5"
          value={courseId}
          onChange={(e) => {
            setCourseId(e.target.value);
            setLectureId("");
          }}
        >
          <option value="">Choose a course</option>
          {picker.map((p) => (
            <option key={p.course_id} value={p.course_id}>
              {p.name} · {p.term}
            </option>
          ))}
        </select>
      </label>
      <label className="text-[12.5px] font-medium text-muted">
        Lecture
        <select className="field mt-1.5" value={lectureId} disabled={!course} onChange={(e) => setLectureId(e.target.value)}>
          <option value="">Choose a lecture</option>
          {course?.lectures.map((l) => (
            <option key={l.id} value={l.id}>
              {l.number ? `Lecture ${l.number} · ` : ""}
              {l.label}
            </option>
          ))}
        </select>
      </label>
      <div className="flex justify-end min-[520px]:col-span-2">
        <button type="submit" className="btn btn-primary" disabled={!lectureId || busy}>
          {busy ? "Moving…" : "Move to lecture"}
        </button>
      </div>
    </form>
  );
}

export default function UnsortedPage() {
  const [data, setData] = useState<UnsortedResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      setData(await api.get<UnsortedResponse>("/api/courses/unsorted"));
    } catch (e) {
      setError(errorText(e));
    }
  }
  useEffect(() => {
    queueMicrotask(() => void load());
  }, []);

  const summaries = useMemo(() => data?.summaries ?? [], [data]);
  const items = useMemo(() => summaries.map(summaryItem), [summaries]);
  const { items: shown, remove } = useDismissable(items, () => void load());

  return (
    <CommandCtx.Provider value={{ tab: "courses" }}>
      <div className="sticky-glass sticky top-0 z-30 -mx-4 px-4 pb-2.5 pt-2 md:static md:mx-0 md:px-0 md:pt-0">
        <CommandBox />
      </div>
      <Link href="/courses" className="btn -ml-1 mt-3 pl-3">
        <ChevronLeft aria-hidden className="size-4" /> All courses
      </Link>
      <PageHeader title="Unsorted" eyebrow="Circleback" context={data ? <span>Summaries that matched no lecture. Search still finds them.</span> : null} />
      {error && (
        <Panel className="mt-4">
          <ErrorLine text={error} onRetry={() => void load()} />
        </Panel>
      )}
      {!data && !error && (
        <Panel className="mt-4">
          <SkeletonRows count={4} />
        </Panel>
      )}
      {data && (
        <Panel className="mt-4">
          {shown.length === 0 ? (
            <EmptyState text="Nothing unsorted." />
          ) : (
            <ul aria-label="Unsorted lectures" className="rows">
              {shown.map((it) => {
                const s = summaries.find((x) => `sum-${x.document_id}` === it.id);
                if (!s) return null;
                return (
                  <ItemRow
                    key={it.id}
                    item={it}
                    onDelete={remove}
                    body={
                      <div className={BODY_CLASS} data-testid="unsorted-body">
                        <MovePicker summary={s} picker={data.picker} onMoved={() => void load()} />
                        <SummaryView summary={s} />
                      </div>
                    }
                  />
                );
              })}
            </ul>
          )}
        </Panel>
      )}
    </CommandCtx.Provider>
  );
}
