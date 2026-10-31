"use client";
/** One handwritten note: the ORIGINAL photo beside (>= 768px) or above the typed transcription, with Edit / Save / Cancel. */
import { useState } from "react";
import { Pencil, Trash2, X } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { Block, HandNote } from "@/lib/types";
import { useToast } from "../Toast";
import { BlockList, UNCERTAIN_HINT, hasUncertain } from "./BlockView";

export function NoteCard({ note, onChange, onDelete }: { note: HandNote; onChange: (n: HandNote) => void; onDelete: (n: HandNote) => void }) {
  const toast = useToast();
  const [edit, setEdit] = useState(false);
  const [draft, setDraft] = useState<Block[]>(note.blocks);
  const [saving, setSaving] = useState(false);
  const [zoom, setZoom] = useState(false);
  const blocks = edit ? draft : note.blocks;

  async function save() {
    setSaving(true);
    try {
      const updated = await api.patch<HandNote>(`/api/courses/notes/${note.id}`, { blocks: draft });
      onChange(updated);
      setEdit(false);
    } catch (e) {
      toast({ text: `Could not save: ${errorText(e)}`, tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="rounded-[16px] border border-line bg-sunken p-3" data-testid="hand-note" aria-label={note.label}>
      <header className="mb-2.5 flex items-center justify-between gap-2">
        <h4 className="min-w-0 truncate text-[13.5px] font-semibold">
          {note.label}
          {note.edited && <span className="ml-2 text-[12px] font-normal text-muted">Edited</span>}
        </h4>
        <span className="flex shrink-0 items-center">
          {!edit && (
            <button type="button" className="btn" onClick={() => { setDraft(note.blocks); setEdit(true); }}>
              <Pencil aria-hidden className="size-3.5" /> Edit
            </button>
          )}
          {!edit && (
            <button type="button" aria-label={`Delete ${note.label}`} onClick={() => onDelete(note)} className="flex size-11 items-center justify-center rounded-full text-muted hover:bg-danger-soft hover:text-danger">
              <Trash2 aria-hidden className="size-4" />
            </button>
          )}
        </span>
      </header>
      <div className="md:grid md:grid-cols-[minmax(0,260px)_minmax(0,1fr)] md:gap-4">
        <button type="button" onClick={() => setZoom(true)} aria-label="Enlarge original photo" className="mb-3 block w-full overflow-hidden rounded-[12px] border border-line md:mb-0">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={note.image_url} alt={`Original handwritten notes: ${note.label}`} className="max-h-[320px] w-full object-contain md:max-h-[520px]" loading="lazy" />
        </button>
        <div className="min-w-0 text-[14px]">
          {note.blocks.length === 0 && !edit ? <p className="text-muted">No text was read from this page.</p> : <BlockList blocks={blocks} edit={edit} onChange={(i, b) => setDraft((d) => d.map((x, j) => (j === i ? b : x)))} onDelete={(i) => setDraft((d) => d.filter((_, j) => j !== i))} />}
          {hasUncertain(blocks) && <p className="mt-3 text-[12.5px] text-muted"><span className="font-semibold text-warning">[?]</span> {UNCERTAIN_HINT}</p>}
          {note.ai && <p className="mt-2 text-[12px] text-muted">Typed by {note.ai.model}. Your edits win.</p>}
          {edit && (
            <div className="mt-3 flex justify-end gap-2">
              <button type="button" className="btn" onClick={() => { setDraft(note.blocks); setEdit(false); }}>
                Cancel
              </button>
              <button type="button" className="btn btn-primary" disabled={saving} onClick={() => void save()}>
                {saving ? "Saving…" : "Save"}
              </button>
            </div>
          )}
        </div>
      </div>
      {zoom && (
        <div role="dialog" aria-modal="true" aria-label="Original photo" className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4" onClick={() => setZoom(false)} onKeyDown={(e) => e.key === "Escape" && setZoom(false)}>
          <button type="button" autoFocus aria-label="Close photo" className="absolute right-3 top-3 flex size-11 items-center justify-center rounded-full bg-white/15 text-white" onClick={() => setZoom(false)}>
            <X aria-hidden className="size-5" />
          </button>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={note.image_url} alt={`Original handwritten notes, enlarged: ${note.label}`} className="max-h-full max-w-full object-contain" />
        </div>
      )}
    </article>
  );
}
