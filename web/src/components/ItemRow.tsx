"use client";
/**
 * The one-line row: type icon (tinted by source) + title + one meta. Everything else lives in the
 * description, which is closed by default and toggled by click / Enter / Space. Delete = swipe left
 * on touch, or the trash icon on hover / focus for mouse and keyboard. The parent list owns the
 * optimistic remove.
 */
import { useId, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from "react";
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
import { letterOf, minutesUntil, sourceOf, statusOf, tileTone } from "@/lib/ui";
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
const SOON_MINUTES = 180;

interface Props {
  item: ItemOut;
  onDelete?: (item: ItemOut) => void;
  defaultOpen?: boolean;
  /** Tools open their link in one tap instead of a description. */
  href?: string | null;
  /** "letter" shows a favicon-style initial tile instead of the type icon (Tools). */
  tile?: "icon" | "letter";
  /** Answers wrap their sentence instead of truncating (the answer is the surface). */
  wrap?: boolean;
  /** Replaces the standard description (Courses renders its own lecture detail). */
  body?: ReactNode;
}

export function ItemTile({ item, tile = "icon" }: { item: ItemOut; tile?: "icon" | "letter" }) {
  const Icon = KIND_ICON[item.kind] ?? FileText;
  if (tile === "letter") {
    return (
      <span aria-hidden className="src-tile font-display text-[17px] leading-none" data-src={tileTone(item.title)}>
        {letterOf(item.title)}
      </span>
    );
  }
  return (
    <span aria-hidden className="src-tile" data-src={sourceOf(item)} data-tone={item.overdue ? "warning" : undefined}>
      <Icon className="size-[16px]" strokeWidth={2.2} />
      {item.kind === "source" && <span className="status-dot" data-status={statusOf(item.meta)} />}
    </span>
  );
}

export function ItemRow({ item, onDelete, defaultOpen = false, href, tile = "icon", wrap = false, body }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [mounted, setMounted] = useState(defaultOpen);
  const [dx, setDx] = useState(0);
  const [dragging, setDragging] = useState(false);
  const start = useRef<{ x: number; y: number; id: number; horizontal: boolean | null } | null>(null);
  const descId = useId();
  const canDelete = Boolean(item.dismiss_url && onDelete);
  const mins = item.overdue ? null : minutesUntil(item.due_at);
  const soon = mins !== null && mins >= 0 && mins <= SOON_MINUTES && (item.kind === "deadline" || item.kind === "event" || item.kind === "task");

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
      setDx(-600);
      onDelete(item);
      return;
    }
    setDx(0);
  }

  const metaTone = item.overdue ? "text-warning font-medium" : soon ? "text-accent font-medium" : "text-muted";

  const surface = (
    <>
      <ItemTile item={item} tile={tile} />
      <span className={`min-w-0 flex-1 ${wrap ? "py-3 leading-snug" : "truncate"} ${open ? "font-medium" : ""}`}>{item.title}</span>
      {item.changed && <span className="size-2 shrink-0 rounded-full bg-grad shadow-[0_0_10px_var(--glow-2)]" aria-label="Changed" role="img" />}
      {item.meta && (
        <span
          className={`meta shrink-0 transition-opacity duration-[var(--dur-fast)] ${metaTone} ${canDelete ? "[@media(hover:hover)]:group-hover:opacity-0 group-has-[:focus-visible]:opacity-0" : ""}`}
        >
          {item.meta}
        </span>
      )}
    </>
  );

  const hit =
    "row-hit flex min-h-[var(--row-min)] min-w-0 flex-1 items-center gap-3 rounded-[14px] pl-2.5 pr-3 text-left text-[15px] focus-visible:outline-offset-[-2px]";

  return (
    <li className="group relative list-none overflow-hidden" data-testid="item-row" data-item-id={item.id} data-open={open || undefined}>
      {canDelete && dx < 0 && (
        <div aria-hidden className="absolute inset-0 flex items-center justify-end gap-2 bg-[linear-gradient(90deg,transparent,rgb(225_29_72/0.85))] pr-5 text-[13px] font-semibold text-white">
          <Trash2 className="size-[18px]" /> Delete
        </div>
      )}
      {item.overdue && <span aria-hidden className="absolute bottom-2.5 left-0 top-2.5 z-[1] w-[3px] rounded-r-full bg-[linear-gradient(#f59e0b,#e11d48)] shadow-[0_0_12px_rgb(245_158_11/0.8)]" />}
      <div
        className={`relative ${dx < 0 ? "bg-solid" : "bg-[var(--row-bg)]"}`}
        style={{
          transform: dx ? `translateX(${dx}px)` : undefined,
          transition: dragging ? "none" : "transform var(--dur-spring) var(--ease-spring)",
          touchAction: "pan-y",
        }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
      >
        <div className="flex items-stretch px-1 py-0.5">
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer" className={hit}>
              {surface}
            </a>
          ) : (
            <button
              type="button"
              aria-expanded={open}
              aria-controls={descId}
              onClick={() => {
                setMounted(true);
                setOpen((o) => !o);
              }}
              className={hit}
            >
              {surface}
            </button>
          )}
        </div>
          {canDelete && (
            <button
              type="button"
              aria-label={`Delete ${item.title}`}
              onClick={() => onDelete?.(item)}
              className="pointer-events-none absolute right-1.5 top-[5px] z-[3] flex size-11 items-center justify-center rounded-full text-muted opacity-0 group-hover:pointer-events-auto group-has-[:focus-visible]:pointer-events-auto transition-[opacity,color,background-color] duration-[var(--dur-fast)] hover:bg-danger-soft hover:text-danger focus-visible:pointer-events-auto focus-visible:opacity-100 group-hover:opacity-100 group-has-[:focus-visible]:opacity-100 [@media(hover:none)]:hidden"
            >
              <Trash2 aria-hidden className="size-[17px]" />
            </button>
          )}
        {!href && (
          <div
            id={descId}
            className="collapse-grid"
            data-open={open}
            role={open ? "region" : undefined}
            aria-label={open ? `${item.title} details` : undefined}
            inert={!open}
          >
            <div>{mounted && (body ?? <ItemDescription item={item} />)}</div>
          </div>
        )}
      </div>
    </li>
  );
}
