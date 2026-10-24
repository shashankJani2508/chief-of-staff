"use client";
/** Web Share Target: shared text becomes a New task sheet; Save -> POST /api/tasks. */
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, errorText } from "@/lib/api";
import type { AddedResult } from "@/lib/types";
import { AddedLine } from "@/components/ResultView";

function ShareInner() {
  const p = useSearchParams();
  const router = useRouter();
  const initial = [p.get("title"), p.get("text"), p.get("url")].filter(Boolean).join(" ").slice(0, 300);
  const [title, setTitle] = useState(initial);
  const [due, setDue] = useState("");
  const [added, setAdded] = useState<AddedResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (added) return <AddedLine added={added} />;
  return (
    <form
      className="space-y-3 pt-3"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          setAdded(await api.post<AddedResult>("/api/tasks", { title, due_text: due || undefined }));
        } catch (err) {
          setError(errorText(err));
        }
      }}
    >
      <h1 className="px-1 text-lg font-semibold tracking-tight">New task</h1>
      <label className="block text-[13px] text-muted">
        Task
        <input required value={title} onChange={(e) => setTitle(e.target.value)} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
      </label>
      <label className="block text-[13px] text-muted">
        When (optional, e.g. &quot;Fri 5pm&quot;)
        <input value={due} onChange={(e) => setDue(e.target.value)} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
      </label>
      <div className="flex gap-2">
        <button type="submit" className="min-h-11 rounded-[var(--radius-sm)] bg-accent px-4 font-semibold text-accent-contrast">
          Save
        </button>
        <button type="button" onClick={() => router.push("/today")} className="min-h-11 rounded-[var(--radius-sm)] border border-line px-4 text-sm">
          Cancel
        </button>
      </div>
      {error && <p className="text-sm text-danger">{error}</p>}
    </form>
  );
}

export default function SharePage() {
  return (
    <Suspense fallback={null}>
      <ShareInner />
    </Suspense>
  );
}
