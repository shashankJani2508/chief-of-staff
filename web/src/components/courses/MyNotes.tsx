"use client";
/** "My notes" of a lecture: handwritten uploads (camera or gallery), consent step, progress, and the note cards. */
import { useRef, useState } from "react";
import { Camera, Image as ImageIcon, RotateCw } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import type { HandNote } from "@/lib/types";
import { useToast } from "../Toast";
import { NoteCard } from "./NoteCard";
import { Label } from "./SummaryView";

const MAX_SIDE = 2000;

/** Downscale to <= 2000 px JPEG (quality 0.85) by redrawing on a canvas, which also drops EXIF. Returns base64 (no prefix). */
export async function prepareImage(file: File): Promise<string> {
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bmp.width * k));
  canvas.height = Math.max(1, Math.round(bmp.height * k));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("no canvas");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
  bmp.close?.();
  const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/jpeg", 0.85));
  if (!blob) throw new Error("encode failed");
  const buf = new Uint8Array(await blob.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return btoa(bin);
}

type Phase = { k: "idle" } | { k: "working"; text: string } | { k: "consent" } | { k: "error"; text: string; retry: boolean };

function calm(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 413) return "That photo is too large even after shrinking. Try a closer crop.";
    if (e.status === 415) return "That file type is not supported. Use a JPEG, PNG or WebP photo.";
    if (e.status === 502) return "The transcription service is not available right now. Your photo was not saved.";
    if (e.offline) return "Offline. Check your connection and retry.";
    return e.message;
  }
  return "Something went wrong preparing that photo.";
}

export function MyNotes({ lectureId, initial }: { lectureId: number; initial: HandNote[] }) {
  const toast = useToast();
  const [notes, setNotes] = useState(initial);
  const [phase, setPhase] = useState<Phase>({ k: "idle" });
  const [agreed, setAgreed] = useState(false);
  const pending = useRef<string | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);

  async function send(consent: boolean) {
    const image_b64 = pending.current;
    if (!image_b64) return;
    setPhase({ k: "working", text: "Reading your handwriting…" });
    try {
      const note = await api.post<HandNote>(`/api/courses/lectures/${lectureId}/notes`, { image_b64, mime: "image/jpeg", ai_consent: consent, label: null });
      pending.current = null;
      setAgreed(false);
      setNotes((n) => [note, ...n]);
      setPhase({ k: "idle" });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message === "consent_required") setPhase({ k: "consent" });
      else setPhase({ k: "error", text: calm(e), retry: true });
    }
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    setPhase({ k: "working", text: "Preparing photo…" });
    try {
      pending.current = await prepareImage(file);
    } catch {
      pending.current = null;
      setPhase({ k: "error", text: "Could not read that image. Try another photo.", retry: false });
      return;
    }
    await send(false);
  }

  async function remove(n: HandNote) {
    const index = notes.findIndex((x) => x.id === n.id);
    setNotes((cur) => cur.filter((x) => x.id !== n.id));
    const reinsert = () =>
      setNotes((cur) => {
        if (cur.some((x) => x.id === n.id)) return cur;
        const next = [...cur];
        next.splice(Math.min(index, next.length), 0, n);
        return next;
      });
    try {
      if (n.dismiss_url) await api.post(n.dismiss_url);
      toast({
        text: "Deleted",
        seconds: 5,
        undo: async () => {
          reinsert();
          try {
            if (n.dismiss_url) await api.post(n.dismiss_url.replace(/\/dismiss$/, "/restore"));
          } catch {
            toast({ text: "Could not restore.", tone: "error" });
          }
        },
      });
    } catch {
      reinsert();
      toast({ text: "Could not delete.", tone: "error" });
    }
  }

  const busy = phase.k === "working";
  return (
    <div data-testid="my-notes" className="space-y-3">
      <Label>My notes{notes.length ? ` · ${notes.length}` : ""}</Label>
      {notes.map((n) => (
        <NoteCard key={n.id} note={n} onDelete={(x) => void remove(x)} onChange={(u) => setNotes((cur) => cur.map((x) => (x.id === u.id ? u : x)))} />
      ))}
      <input ref={camera} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-label="Take a photo of handwritten notes" data-testid="note-camera" onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = ""; }} />
      <input ref={gallery} type="file" accept="image/*" className="sr-only" tabIndex={-1} aria-label="Choose a photo of handwritten notes" data-testid="note-gallery" onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = ""; }} />
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => gallery.current?.click()}>
          <ImageIcon aria-hidden className="size-4" /> Upload handwritten notes
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => camera.current?.click()}>
          <Camera aria-hidden className="size-4" /> Take photo
        </button>
      </div>
      {busy && (
        <p role="status" className="flex items-center gap-2 text-[13.5px] text-muted" data-testid="note-progress">
          <span aria-hidden className="skeleton inline-block h-2 w-16 rounded-full" /> {phase.text}
        </p>
      )}
      {phase.k === "consent" && (
        <div role="alert" className="space-y-3 rounded-[14px] border border-[color-mix(in_oklab,var(--warning)_40%,transparent)] bg-warning-soft p-3.5" data-testid="consent-notice">
          <p className="text-[13.5px]">Free Gemini keys: Google may use what you send to improve its products. Only upload notes you are fine sharing.</p>
          <label className="flex min-h-11 cursor-pointer items-start gap-2.5 text-[13.5px] font-medium">
            <input type="checkbox" required checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="mt-0.5 size-5 shrink-0 accent-[var(--accent)]" />
            Send this photo to Google&apos;s Gemini (free tier) to be transcribed
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" className="btn" onClick={() => { pending.current = null; setAgreed(false); setPhase({ k: "idle" }); }}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" disabled={!agreed} onClick={() => void send(true)}>
              Send and transcribe
            </button>
          </div>
        </div>
      )}
      {phase.k === "error" && (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-[13.5px] text-danger" data-testid="note-error">
          <span className="min-w-0 flex-1">{phase.text}</span>
          {phase.retry && (
            <button type="button" className="btn" onClick={() => void send(false)}>
              <RotateCw aria-hidden className="size-4" /> Retry
            </button>
          )}
        </div>
      )}
    </div>
  );
}
