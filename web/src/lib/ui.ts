/**
 * UI-only helpers (no API contract): source identity, IST greeting/date, status from a meta line.
 * Everything is derived from fields the API already returns; nothing here is sent anywhere.
 */
import type { ItemOut } from "./types";

export type SourceKey = "drive" | "gmail" | "calendar" | "nexus" | "laptop" | "granola" | "keep" | "fixture" | "none";

const SOURCE_PATTERNS: [SourceKey, RegExp][] = [
  ["gmail", /\bgmail\b|\bemail\b|\binbox\b/i],
  ["drive", /\bdrive\b/i],
  ["calendar", /\bcalendar\b/i],
  ["nexus", /\bnexus\b/i],
  ["granola", /\bgranola\b/i],
  ["keep", /\bkeep\b/i],
  ["laptop", /\blaptop\b/i],
];

export const SOURCE_LABEL: Record<SourceKey, string> = {
  drive: "Google Drive",
  gmail: "Gmail",
  calendar: "Google Calendar",
  nexus: "Nexus",
  laptop: "Laptop",
  granola: "Granola",
  keep: "Google Keep",
  fixture: "Fixture",
  none: "",
};

function match(text: string | null | undefined): SourceKey | null {
  if (!text) return null;
  for (const [k, re] of SOURCE_PATTERNS) if (re.test(text)) return k;
  return null;
}

/** Best-effort source identity for an item, from the fields it already carries. */
export function sourceOf(item: ItemOut): SourceKey {
  const d = item.description ?? {};
  if (item.kind === "source") return match(item.title) ?? "none";
  const fields = d.fields ?? [];
  const src = fields.find((f) => /^(source|from source)$/i.test(f.label))?.value;
  const where = fields.find((f) => /^(where|folder|path)$/i.test(f.label))?.value;
  const byField = match(src) ?? match(where);
  if (byField) return byField;
  if (src && /fixture/i.test(src)) return "fixture";
  if ((d.links ?? []).some((l) => l.laptop_path) || (d.quotes ?? []).some((q) => q.laptop_only)) return "laptop";
  if (item.kind === "email" || item.kind === "draft") return "gmail";
  if (item.kind === "event" || item.kind === "proposal") return "calendar";
  if (item.kind === "deadline") return "nexus";
  if (item.kind === "meeting") return "granola";
  return item.fixture ? "fixture" : "none";
}

export type Status = "ok" | "error" | "retrying" | "syncing" | "off" | "unknown";

/**
 * Health from a Settings source row's one meta line ("Synced 7:55 AM", "Off", "Failed at 07:55,
 * retrying"). Anything not recognised is "unknown" (neutral dot): a row existing never means healthy.
 */
export function statusOf(meta: string | null | undefined): Status {
  const m = (meta ?? "").trim();
  if (/retry/i.test(m)) return "retrying";
  if (/fail|error|broken|expired|denied|revoked/i.test(m)) return "error";
  if (/syncing|indexing|in progress/i.test(m)) return "syncing";
  if (!m || /^(off|never|disabled|not connected|not configured|unavailable|not available)/i.test(m)) return "off";
  if (/^(synced|connected|ok|healthy|up to date)/i.test(m)) return "ok";
  return "unknown";
}

const IST = "Asia/Kolkata";

export function istHour(now = new Date()): number {
  return Number(new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "numeric", hourCycle: "h23" }).format(now));
}

export function greeting(now = new Date()): string {
  const h = istHour(now);
  if (h < 5) return "Good evening";
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export function istLongDate(now = new Date()): string {
  return new Intl.DateTimeFormat("en-IN", { timeZone: IST, weekday: "long", day: "numeric", month: "long" }).format(now);
}

/** Minutes until an ISO time (negative if past), or null. */
export function minutesUntil(iso: string | null | undefined, now = Date.now()): number | null {
  if (!iso) return null;
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? null : Math.round((t - now) / 60000);
}

export function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

/** Initials for a letter tile ("Case summariser" -> "C", "FSA" alias wins when given). */
export function letterOf(title: string): string {
  const t = title.replace(/\(.*?\)/g, "").trim();
  return (t.match(/[A-Za-z0-9]/)?.[0] ?? "•").toUpperCase();
}

/** Stable hue bucket for letter tiles, mapped onto the source palette so it stays on-brand. */
const TILE_SOURCES: SourceKey[] = ["nexus", "calendar", "drive", "keep", "gmail", "granola", "laptop"];
export function tileTone(title: string): SourceKey {
  let h = 0;
  for (const ch of title) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return TILE_SOURCES[h % TILE_SOURCES.length];
}

const IST_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" });
const IST_HM = new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "numeric", minute: "numeric", hourCycle: "h23" });
const IST_CLOCK = new Intl.DateTimeFormat("en-IN", { timeZone: IST, hour: "numeric", minute: "2-digit", hour12: true });

/** "2026-10-25" for the IST calendar day of a date. */
export function istDayKey(d: Date): string {
  return IST_DAY.format(d);
}

/** Hours since IST midnight as a float (10:30 -> 10.5). */
export function istHourFloat(d: Date): number {
  const [h, m] = IST_HM.format(d).split(":").map(Number);
  return h + m / 60;
}

/** "10:20 am" in IST. */
export function istClock(d: Date): string {
  return IST_CLOCK.format(d).replace(/\s?(am|pm)$/i, (s) => ` ${s.trim().toUpperCase()}`);
}

/** "in 45 min", "in 2 h 10 min", "in 3 days" (or "now"). */
export function relativeIn(mins: number): string {
  if (mins <= 0) return "now";
  if (mins < 60) return `in ${mins} min`;
  if (mins < 60 * 24) {
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m ? `in ${h} h ${m} min` : `in ${h} h`;
  }
  const d = Math.round(mins / (60 * 24));
  return `in ${d} day${d === 1 ? "" : "s"}`;
}
