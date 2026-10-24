"use client";
/**
 * Renders a CommandOut.result by its `type`. The refusal renders exactly the refusal line and
 * nothing else. Navigate results push the router; everything else stays on the current tab.
 */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Copy, ExternalLink, X } from "lucide-react";
import { api, asResult, errorText, sendCommand } from "@/lib/api";
import type { AddedResult, CommandResult, DraftResult, PackResult, ProposalResult } from "@/lib/types";
import { REFUSAL } from "@/lib/types";
import { useCommandContext } from "./CommandContext";
import { ItemList } from "./ItemList";
import { ItemRow } from "./ItemRow";

import { useToast } from "./Toast";

interface Props {
  result: CommandResult;
  onResult?: (r: CommandResult) => void;
  onClear?: () => void;
}

export function ResultView({ result, onResult, onClear }: Props) {
  const ctx = useCommandContext();
  const router = useRouter();
  const [local, setLocal] = useState<CommandResult | null>(null);
  const shown = local ?? result;
  const set = (r: CommandResult) => (onResult ? onResult(r) : setLocal(r));

  useEffect(() => {
    if (result.type === "navigate") {
      const qs = new URLSearchParams(result.params ?? {}).toString();
      router.push(`/${result.tab}${qs ? `?${qs}` : ""}`);
    }
  }, [result, router]);

  switch (shown.type) {
    case "message":
      return <p className="px-3 py-2 text-sm" data-testid="result-message">{shown.text}</p>;
    case "refusal":
      return (
        <p className="px-3 py-2 text-sm" data-testid="result-refusal">
          {REFUSAL}
        </p>
      );
    case "navigate":
      return shown.text ? <p className="px-3 py-2 text-sm text-muted">{shown.text}</p> : null;
    case "chips":
      return (
        <div className="px-3 py-2" data-testid="result-chips">
          {shown.text && <p className="mb-2 text-sm">{shown.text}</p>}
          <div className="flex flex-wrap gap-2">
            {shown.chips.slice(0, 3).map((c) => (
              <button
                key={c.command}
                type="button"
                className="min-h-11 rounded-full border border-line-strong px-4 text-sm hover:border-accent hover:text-accent"
                onClick={async () => {
                  try {
                    set(await sendCommand(c.command, ctx));
                  } catch (e) {
                    set({ type: "message", text: errorText(e) });
                  }
                }}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>
      );
    case "items":
      return <ItemList items={shown.items} emptyText={shown.empty_text ?? "Nothing matched."} label="Results" />;
    case "answer":
      return (
        <ul data-testid="result-answer">
          <ItemRow item={shown.item} />
        </ul>
      );
    case "pack":
      return <PackView pack={shown} />;
    case "draft":
      return <DraftSheet draft={shown} onClose={onClear} />;
    case "proposal":
      return <ProposalCard proposal={shown} onDone={set} onCancel={onClear} />;
    case "added":
      return <AddedLine added={shown} />;
    default:
      return null;
  }
}

export function PackView({ pack }: { pack: PackResult }) {
  return (
    <div data-testid="pack-view">
      <p className="truncate px-3 py-2 text-sm font-medium">{pack.header}</p>
      {pack.sections.map((s) => (
        <PackSection key={s.key} section={s} />
      ))}
    </div>
  );
}

function PackSection({ section }: { section: PackResult["sections"][number] }) {
  const [open, setOpen] = useState(!section.collapsed);
  if (section.items.length === 0) return null;
  return (
    <section>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className={`flex min-h-11 w-full items-center px-3 pt-3 text-left text-[12px] font-semibold uppercase tracking-wide ${section.tone === "warning" ? "text-warning" : "text-muted"}`}
        >
          {section.title} <span className="tabular ml-2 font-normal">{section.items.length}</span>
        </button>
      </h2>
      {open && <ItemList items={section.items} />}
    </section>
  );
}

export function AddedLine({ added }: { added: AddedResult }) {
  const [state, setState] = useState<"added" | "undone" | "error">("added");
  const [canUndo, setCanUndo] = useState(Boolean(added.undo_url));
  useEffect(() => {
    if (!added.undo_url) return;
    const t = setTimeout(() => setCanUndo(false), (added.undo_seconds ?? 5) * 1000);
    return () => clearTimeout(t);
  }, [added]);
  return (
    <div role="status" aria-live="polite" className="flex min-h-[var(--row-min)] items-center gap-2 px-3 text-sm" data-testid="result-added">
      <Check aria-hidden className="size-4 text-success" />
      <span className="min-w-0 flex-1 truncate">{state === "undone" ? "Undone." : state === "error" ? "Could not undo." : added.text}</span>
      {canUndo && state === "added" && (
        <button
          type="button"
          className="min-h-11 rounded-[var(--radius-sm)] px-3 font-semibold text-accent hover:bg-sunken"
          onClick={async () => {
            try {
              await api.post(added.undo_url!);
              setState("undone");
            } catch {
              setState("error");
            }
          }}
        >
          Undo
        </button>
      )}
    </div>
  );
}

export function ProposalCard({
  proposal,
  onDone,
  onCancel,
}: {
  proposal: ProposalResult;
  onDone: (r: CommandResult) => void;
  onCancel?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const base = `/api/actions/proposals/${encodeURIComponent(proposal.proposal_id)}`;
  return (
    <div className="mx-2 my-2 rounded-[var(--radius-md)] border border-line bg-raised" data-testid="proposal">
      <ul>
        <ItemRow item={proposal.item} defaultOpen />
      </ul>
      <div className="flex flex-wrap gap-2 px-3 pb-3">
        <button
          type="button"
          disabled={busy}
          className="min-h-11 rounded-[var(--radius-sm)] bg-accent px-4 text-sm font-semibold text-accent-contrast disabled:opacity-60"
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              const r = await api.post<unknown>(`${base}/confirm`, { token: proposal.confirm_token });
              onDone(asResult(r, "Added."));
            } catch (e) {
              setError(errorText(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          Confirm
        </button>
        <button
          type="button"
          className="min-h-11 rounded-[var(--radius-sm)] border border-line px-4 text-sm hover:bg-sunken"
          onClick={() => {
            const box = document.getElementById("command-box") as HTMLInputElement | null;
            if (box) {
              box.value = proposal.item.title;
              box.focus();
            }
          }}
        >
          Edit
        </button>
        <button
          type="button"
          disabled={busy}
          className="min-h-11 rounded-[var(--radius-sm)] px-4 text-sm text-muted hover:bg-sunken"
          onClick={async () => {
            try {
              await api.post(`${base}/cancel`);
            } catch {
              /* cancel is best-effort; nothing was created */
            }
            toast({ text: "Cancelled. Nothing was added." });
            onCancel?.();
          }}
        >
          Cancel
        </button>
      </div>
      {error && <p className="px-3 pb-3 text-sm text-danger">{error}</p>}
    </div>
  );
}

export function DraftSheet({ draft, onClose }: { draft: DraftResult; onClose?: () => void }) {
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [copied, setCopied] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  async function save() {
    try {
      await api.patch(`/api/drafts/${encodeURIComponent(draft.draft_id)}`, { subject, body });
      setSaveError(null);
    } catch (e) {
      setSaveError(errorText(e));
    }
  }

  return (
    <div
      role="dialog"
      aria-label="Email draft"
      className="mx-2 my-2 space-y-3 rounded-[var(--radius-md)] border border-line bg-raised p-3"
      data-testid="draft-sheet"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-sm font-medium">Draft{draft.to ? ` to ${draft.to}` : ""}</p>
        {onClose && (
          <button type="button" aria-label="Close draft" onClick={onClose} className="flex size-11 items-center justify-center rounded-[var(--radius-sm)] text-muted hover:bg-sunken">
            <X aria-hidden className="size-4" />
          </button>
        )}
      </div>
      <label className="block text-[13px] text-muted">
        Subject
        <input
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          onBlur={save}
          className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text"
        />
      </label>
      <label className="block text-[13px] text-muted">
        Body
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onBlur={save}
          rows={8}
          className="mt-1 block w-full rounded-[var(--radius-sm)] border border-line bg-surface p-3 text-[15px] text-text"
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="inline-flex min-h-11 items-center gap-2 rounded-[var(--radius-sm)] bg-accent px-4 text-sm font-semibold text-accent-contrast"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(`Subject: ${subject}\n\n${body}`);
              setCopied(true);
              setTimeout(() => setCopied(false), 2000);
            } catch {
              setCopied(false);
            }
          }}
        >
          <Copy aria-hidden className="size-4" /> {copied ? "Copied" : "Copy"}
        </button>
        {draft.gmail_compose_url && (
          <a
            href={draft.gmail_compose_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center gap-1 rounded-[var(--radius-sm)] border border-line px-4 text-sm hover:bg-sunken"
          >
            Open in Gmail <ExternalLink aria-hidden className="size-3.5" />
          </a>
        )}
      </div>
      <p className="text-[13px] text-muted">{draft.note ?? "Draft only. Nothing is sent from this app."}</p>
      {saveError && <p className="text-[13px] text-danger">{saveError}</p>}
    </div>
  );
}
