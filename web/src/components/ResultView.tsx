"use client";
/**
 * Renders a CommandOut.result by its `type`. The refusal renders exactly the refusal line and
 * nothing else. Navigate results push the router; everything else stays on the current tab.
 */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, ChevronRight, Copy, ExternalLink, Sparkles, X } from "lucide-react";
import { api, asResult, errorText, sendCommand } from "@/lib/api";
import type { AddedResult, CommandResult, DraftResult, ItemOut, PackResult, ProposalResult } from "@/lib/types";
import { REFUSAL } from "@/lib/types";
import { useCommandContext } from "./CommandContext";
import { ItemList } from "./ItemList";
import { ItemRow } from "./ItemRow";

import { useToast } from "./Toast";

interface Props {
  result: CommandResult;
  onResult?: (r: CommandResult) => void;
  onClear?: () => void;
  itemFilter?: (item: ItemOut) => boolean;
}

export function ResultView({ result, onResult, onClear, itemFilter }: Props) {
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
      return <p className="px-4 py-3.5 text-[15px] leading-relaxed" data-testid="result-message">{shown.text}</p>;
    case "refusal":
      return (
        <p className="px-4 py-4 text-[15px] text-muted" data-testid="result-refusal">
          {REFUSAL}
        </p>
      );
    case "navigate":
      return shown.text ? <p className="px-4 py-3.5 text-sm text-muted">{shown.text}</p> : null;
    case "chips":
      return (
        <div className="px-4 py-3.5" data-testid="result-chips">
          {shown.text && <p className="mb-2.5 text-[15px]">{shown.text}</p>}
          <div className="flex flex-wrap gap-2">
            {shown.chips.slice(0, 3).map((c) => (
              <button
                key={c.command}
                type="button"
                className="chip"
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
      return <ItemList items={shown.items} filter={itemFilter} emptyText={shown.empty_text ?? "Nothing matched."} label="Results" />;
    case "answer":
      return (
        <div data-testid="result-answer" className="pb-1 pt-3">
          <p className="flex items-center gap-2 px-4 text-[11.5px] font-semibold uppercase tracking-[0.1em] text-muted">
            <Sparkles aria-hidden className="size-3.5 text-accent" />
            Answer
            {(shown.item.description?.quotes?.length ?? 0) > 0 && (
              <span className="tabular rounded-full bg-accent-soft px-2 py-px text-[11px] tracking-normal text-accent">
                {shown.item.description!.quotes!.length === 1 ? "1 source" : `${shown.item.description!.quotes!.length} sources`}
              </span>
            )}
          </p>
          <ul className="text-[16px]">
            <ItemRow item={shown.item} wrap />
          </ul>
        </div>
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
      <h2 className="break-words px-4 pb-2 pt-5 font-display text-[24px] leading-tight md:text-[28px]">
        <span className="text-grad">{pack.header}</span>
      </h2>
      {pack.sections.map((s) => (
        <PackSection key={s.key} section={s} />
      ))}
    </div>
  );
}

export function PackSection({ section }: { section: PackResult["sections"][number] }) {
  const [open, setOpen] = useState(!section.collapsed);
  if (section.items.length === 0) return null;
  return (
    <section>
      <h3 className="sticky top-[var(--sticky-top)] z-[5] border-y border-line bg-[color-mix(in_oklab,var(--surface-solid)_82%,transparent)] backdrop-blur-xl md:top-0">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className={`flex min-h-12 w-full items-center gap-2 px-4 text-left text-[12px] font-semibold uppercase tracking-[0.1em] ${section.tone === "warning" ? "text-warning" : "text-muted"}`}
        >
          <ChevronRight aria-hidden className={`size-3.5 transition-transform duration-[var(--dur-base)] ${open ? "rotate-90" : ""}`} />
          {section.title.replace(/\s*\(\d+\)$/, "")}
          <span className="tabular rounded-full bg-accent-soft px-2 py-px text-[11px] tracking-normal text-accent">{section.items.length}</span>
        </button>
      </h3>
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
    <div role="status" aria-live="polite" className="flex min-h-[var(--row-min)] items-center gap-3 px-4 text-[15px]" data-testid="result-added">
      <span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-[10px] bg-success-soft text-success shadow-[0_0_18px_-4px_var(--success)]">
        <Check className="size-4" strokeWidth={2.5} />
      </span>
      <span className="min-w-0 flex-1 truncate">{state === "undone" ? "Undone." : state === "error" ? "Could not undo." : added.text}</span>
      {canUndo && state === "added" && (
        <button
          type="button"
          className="min-h-11 rounded-full px-4 font-semibold text-accent hover:bg-accent-soft"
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
    <div className="py-1" data-testid="proposal">
      <ul>
        <ItemRow item={proposal.item} defaultOpen />
      </ul>
      <div className="flex flex-wrap gap-2 px-4 pb-4 min-[360px]:pl-[56px]">
        <button
          type="button"
          disabled={busy}
          className="btn btn-primary"
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              const r = await api.post<unknown>(`${base}/confirm`, { token: proposal.confirm_token });
              onDone(asResult(r, "Added."));
              toast({ text: "Added to your calendar", tone: "success" });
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
          className="btn"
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
          className="min-h-11 rounded-full px-4 text-sm text-muted hover:bg-sunken hover:text-text"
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
      {error && <p className="px-4 pb-4 text-sm text-danger">{error}</p>}
    </div>
  );
}

export function DraftSheet({ draft, onClose }: { draft: DraftResult; onClose?: () => void }) {
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [copied, setCopied] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const toast = useToast();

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
      className="space-y-3.5 p-4"
      data-testid="draft-sheet"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="min-w-0 truncate">
          <span className="font-display text-[22px] leading-none">Draft</span>
          {draft.to && <span className="ml-2 text-sm text-muted">to {draft.to}</span>}
        </p>
        {onClose && (
          <button type="button" aria-label="Close draft" onClick={onClose} className="flex size-11 items-center justify-center rounded-full text-muted hover:bg-sunken">
            <X aria-hidden className="size-4" />
          </button>
        )}
      </div>
      <label className="block text-[12.5px] font-medium text-muted">
        Subject
        <input
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          onBlur={save}
          className="field mt-1.5"
        />
      </label>
      <label className="block text-[12.5px] font-medium text-muted">
        Body
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onBlur={save}
          rows={8}
          className="field mt-1.5 leading-relaxed"
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="btn btn-primary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(`Subject: ${subject}\n\n${body}`);
              setCopied(true);
              toast({ text: "Draft copied", tone: "success", seconds: 2 });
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
            className="btn"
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
