import type { CoursesResponse } from "@/lib/types";

export function initials(name: string | null | undefined): string {
  const parts = (name ?? "").split(/\s+/).filter((w) => /^[A-Za-z]/.test(w));
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase() || "?";
}

export function Avatar({ name, size = 24 }: { name: string | null; size?: number }) {
  return (
    <span
      aria-hidden
      className="bg-grad inline-flex shrink-0 items-center justify-center rounded-full font-semibold leading-none text-white"
      style={{ width: size, height: size, fontSize: Math.round(size * 0.42) }}
    >
      {initials(name)}
    </span>
  );
}

export function defaultTerm(terms: CoursesResponse["terms"]): string | null {
  let best: { term: string; t: number } | null = null;
  for (const t of terms)
    for (const c of t.courses) {
      const at = c.next_lecture ? new Date(c.next_lecture.starts_at).getTime() : NaN;
      if (!Number.isNaN(at) && (!best || at < best.t)) best = { term: t.term, t: at };
    }
  return best?.term ?? terms[terms.length - 1]?.term ?? null;
}

