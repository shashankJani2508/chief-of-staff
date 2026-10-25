"use client";
/**
 * A list of one-line rows with optimistic delete + 5 s Undo. Delete only hides the item in this
 * app (POST dismiss_url); Undo POSTs restore_url and puts the row back where it was.
 * useDismissable() holds that logic so other layouts (the Tools launcher grid) share it.
 */
import { useState } from "react";
import { api, errorText } from "@/lib/api";
import type { ItemOut } from "@/lib/types";
import { ItemRow } from "./ItemRow";
import { EmptyLine } from "./States";
import { useToast } from "./Toast";

const EMPTY: ItemOut[] = [];

export function useDismissable(rawItems: ItemOut[] | null | undefined, onRestored?: () => void) {
  const initial = Array.isArray(rawItems) ? rawItems : EMPTY;
  const [items, setItems] = useState(initial);
  const [prev, setPrev] = useState(initial);
  const toast = useToast();

  // New data from the parent replaces local state (React's "adjust state during render" pattern).
  if (prev !== initial) {
    setPrev(initial);
    setItems(initial);
  }

  async function remove(item: ItemOut) {
    const index = items.findIndex((i) => i.id === item.id);
    setItems((cur) => cur.filter((i) => i.id !== item.id));
    const reinsert = () =>
      setItems((cur) => {
        if (cur.some((i) => i.id === item.id)) return cur;
        const next = [...cur];
        next.splice(Math.min(index, next.length), 0, item);
        return next;
      });
    try {
      if (item.dismiss_url) await api.post(item.dismiss_url);
      toast({
        text: "Deleted",
        seconds: 5,
        undo: async () => {
          reinsert();
          try {
            if (item.restore_url) await api.post(item.restore_url);
            onRestored?.();
          } catch (e) {
            toast({ text: `Could not restore: ${errorText(e)}`, tone: "error" });
          }
        },
      });
    } catch (e) {
      reinsert();
      toast({ text: `Could not delete: ${errorText(e)}`, tone: "error" });
    }
  }

  return { items, remove };
}

interface Props {
  items: ItemOut[];
  emptyText?: string | null;
  openId?: string | null;
  linkKind?: boolean; // tools: rows open their link
  label?: string;
  tile?: "icon" | "letter";
  /** Client-side view filter (Find's type tabs); deleted items stay deleted across filter changes. */
  filter?: (item: ItemOut) => boolean;
  /** Called after an Undo restore succeeds, so a parent that re-fetched meanwhile can reload. */
  onRestored?: () => void;
}

export function ItemList({ items: rawItems, emptyText, openId, linkKind, label, tile, filter, onRestored }: Props) {
  const { items: all, remove } = useDismissable(rawItems, onRestored);
  const items = filter ? all.filter(filter) : all;

  if (items.length === 0) return emptyText ? <EmptyLine text={filter && all.length > 0 ? "Nothing of this type." : emptyText} /> : null;
  return (
    <ul aria-label={label} className="rows">
      {items.map((item) => (
        <ItemRow
          key={item.id}
          item={item}
          onDelete={remove}
          tile={tile}
          defaultOpen={openId === item.id}
          href={linkKind ? linkOf(item) : undefined}
        />
      ))}
    </ul>
  );
}

export function linkOf(item: ItemOut): string | null {
  return item.description?.links?.[0]?.url ?? item.description?.actions?.find((a) => a.href)?.href ?? null;
}
