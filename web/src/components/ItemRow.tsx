"use client";
/**
 * The one-line row: type icon + title + one meta. Everything else lives in the description, which
 * is closed by default and toggled by click / Enter / Space. Delete = swipe left on touch, or the
 * trash icon on hover / focus for mouse and keyboard. The parent list owns the optimistic remove.
 */
import { useId, useRef, useState, type PointerEvent as RPointerEvent } from "react";
import {
  Bell,

  CalendarClock,
  CalendarPlus,
  CircleCheck,
  FileText,
  Lightbulb,
  Mail,

  NotebookPen,
  PenLine,
  Plug,
  Sparkles,
  Trash2,
  Users,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import type { ItemKind, ItemOut } from "@/lib/types";
import { ItemDescription } from "./ItemDescription";

export const KIND_ICON: Record<ItemKind, LucideIcon> = {
  deadline: CalendarClock,
  event: CalendarClock,
  file: FileText,
  email: Mail,
  note: NotebookPen,
  meeting: Users,
  answer: Sparkles,
  task: CircleCheck,
  draft: PenLine,
  brief: Bell,
  tool: Wrench,
  keypoint: Lightbulb,
  proposal: CalendarPlus,
  source: Plug,
};

const KIND_LABEL: Partial<Record<ItemKind, string>> = { keypoint: "Key point" };

export function kindLabel(kind: ItemKind) {
  return KIND_LABEL[kind] ?? kind.charAt(0).toUpperCase() + kind.slice(1);
}

const SWIPE_THRESHOLD = 80;

interface Props {
  item: ItemOut;
  onDelete?: (item: ItemOut) => void;
  defaultOpen?: boolean;
  /** Tools open their link in one tap instead of a description. */
  href?: string | null;
}

export function ItemRow({ item, onDelete, defaultOpen = false, href }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [dx, setDx] = useState(0);
  const [dragging, setDragging] = useState(false);
  const start = useRef<{ x: number; y: number; id: number; horizontal: boolean | null } | null>(null);
  const descId = useId();
  const Icon = KIND_ICON[item.kind] ?? FileText;
  const canDelete = Boolean(item.dismiss_url && onDelete);

  function onPointerDown(e: RPointerEvent) {
    if (!canDelete || e.pointerType === "mouse") return;
    start.current = { x: e.clientX, y: e.clientY, id: e.pointerId, horizontal: null };
  }
  function onPointerMove(e: RPointerEvent) {
    const s = start.current;
    if (!s || s.id !== e.pointerId) return;
    const mx = e.clientX - s.x;
    const my = e.clientY - s.y;
    if (s.horizontal === null && (Math.abs(mx) > 8 || Math.abs(my) > 8)) {
      s.horizontal = Math.abs(mx) > Math.abs(my); // vertical scroll stays native
    }
    if (s.horizontal) {
      setDragging(true);
      setDx(Math.min(0, mx));
    }
  }
  function onPointerEnd() {
    const s = start.current;
    start.current = null;
    setDragging(false);
    if (s?.horizontal && dx < -SWIPE_THRESHOLD && onDelete) {
      setDx(-400);
      onDelete(item);
      return;
    }
    setDx(0);
  }

  const surface = (
    <>
      <Icon aria-hidden className={`size-[18px] shrink-0 ${item.overdue ? "text-warning" : "text-muted"}`} />
      <span className={`min-w-0 flex-1 truncate ${item.overdue ? "text-warning" : ""}`}>{item.title}</span>
      {item.changed && (
        <span className="size-1.5 shrink-0 rounded-full bg-accent" aria-label="Changed" role="img" />
      )}
      {item.meta && (
        <span className={`tabular shrink-0 text-[13px] ${item.overdue ? "text-warning" : "text-muted"}`}>
          {item.meta}
        </span>
      )}
    </>
  );

  return (
    <li className="group relative list-none overflow-hidden" data-testid="item-row" data-item-id={item.id}>
      {canDelete && dx < 0 && (
        <div aria-hidden className="absolute inset-0 flex items-center justify-end bg-danger-soft pr-4 text-danger">
          <Trash2 className="size-5" />
        </div>
      )}
      <div
        className="relative bg-surface"
        style={{
          transform: dx ? `translateX(${dx}px)` : undefined,
          transition: dragging ? "none" : "transform var(--dur-base) var(--ease)",
          touchAction: "pan-y",
        }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
      >
        <div className="flex items-stretch">
          {href ? (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[var(--row-min)] min-w-0 flex-1 items-center gap-3 rounded-[var(--radius-sm)] px-3 text-left hover:bg-sunken"
            >
              {surface}
            </a>
          ) : (
            <button
              type="button"
              aria-expanded={open}
              aria-controls={descId}
              onClick={() => setOpen((o) => !o)}
              className="flex min-h-[var(--row-min)] min-w-0 flex-1 items-center gap-3 rounded-[var(--radius-sm)] px-3 text-left hover:bg-sunken"
            >
              {surface}
            </button>
          )}
          {canDelete && (
            <button
              type="button"
              aria-label={`Delete ${item.title}`}
              onClick={() => onDelete?.(item)}
              className="flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-[var(--radius-sm)] text-muted opacity-0 transition-opacity hover:text-danger focus-visible:opacity-100 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:hidden"
            >
              <Trash2 aria-hidden className="size-[18px]" />
            </button>
          )}
        </div>
        {!href && (
          <div
            id={descId}
            className="collapse-grid"
            data-open={open}
            role={open ? "region" : undefined}
            aria-label={open ? `${item.title} details` : undefined}
          >
            <div>{open && <ItemDescription item={item} />}</div>
          </div>
        )}
      </div>
    </li>
  );
}
