"use client";
/**
 * Settings: connected sources, Google connection, laptop helper devices, notifications, AI policy,
 * past briefs, deleted items and "Delete all my data" (requires typing DELETE).
 */
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Bell, Bot, CalendarDays, GraduationCap, HardDrive, KeyRound, Laptop, Mail, NotebookPen, Plug, RotateCcw, ShieldAlert, UserRound, Users, type LucideIcon } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { DeviceOut, ItemOut, Me, SettingsStatus } from "@/lib/types";
import { sourceOf, statusOf, type SourceKey, type Status } from "@/lib/ui";
import { CommandBox } from "@/components/CommandBox";
import { ItemDescription } from "@/components/ItemDescription";
import { ItemList } from "@/components/ItemList";
import { EmptyLine, ErrorLine, PageHeader, Panel, SectionHeading, SkeletonRows } from "@/components/States";
import { registerSw } from "@/components/SwRegister";
import { useToast } from "@/components/Toast";

function useLoad<T>(url: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.get<T>(url));
    } catch (e) {
      setError(errorText(e));
    }
  }, [url]);
  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);
  return { data, error, load };
}

function b64ToUint8(b64: string): Uint8Array<ArrayBuffer> {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** One settings line: tile + title (+ one meta) + an optional trailing control. */
function SettingRow({ icon, src = "none", title, meta, status, children }: { icon: ReactNode; src?: SourceKey; title: string; meta?: string | null; status?: string; children?: ReactNode }) {
  return (
    <div className="flex min-h-[64px] flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5">
      <span aria-hidden className="src-tile" data-src={src}>
        {icon}
        {status && <span className="status-dot" data-status={status} />}
      </span>
      <span className="min-w-[11rem] flex-1">
        <span className="block truncate text-[15px] font-medium">{title}</span>
        {meta && <span className="block truncate text-[13px] text-muted">{meta}</span>}
      </span>
      {children && <span className="ml-auto flex shrink-0 flex-wrap gap-2">{children}</span>}
    </div>
  );
}

function Group({ title, count, children, aside }: { title: string; count?: number; children: ReactNode; aside?: ReactNode }) {
  return (
    <section aria-label={title}>
      <SectionHeading count={count} action={aside}>
        {title}
      </SectionHeading>
      <Panel>{children}</Panel>
    </section>
  );
}

const SOURCE_ICON: Partial<Record<SourceKey, LucideIcon>> = {
  drive: HardDrive,
  gmail: Mail,
  calendar: CalendarDays,
  nexus: GraduationCap,
  granola: Users,
  keep: NotebookPen,
  laptop: Laptop,
};

const STATUS_LABEL: Record<Status, string> = {
  ok: "Healthy",
  error: "Needs attention",
  retrying: "Retrying",
  syncing: "Syncing",
  off: "Off",
  unknown: "Unknown",
};
const STATUS_TEXT: Record<Status, string> = {
  ok: "text-success",
  error: "text-danger",
  retrying: "text-warning",
  syncing: "text-info",
  off: "text-muted",
  unknown: "text-muted",
};
const STATUS_GLOW: Record<Status, string> = {
  ok: "shadow-[0_18px_40px_-22px_var(--success)]",
  error: "shadow-[0_18px_40px_-18px_var(--danger)] border-[color-mix(in_oklab,var(--danger)_40%,transparent)]",
  retrying: "shadow-[0_18px_40px_-18px_var(--warning)] border-[color-mix(in_oklab,var(--warning)_40%,transparent)]",
  syncing: "shadow-[0_18px_40px_-20px_var(--info)]",
  off: "",
  unknown: "",
};

/** Visual source-health board: a ring summary and one glass card per source; tap a card for details. */
function SourceHealth({ sources }: { sources: ItemOut[] }) {
  const [openId, setOpenId] = useState<string | null>(null);
  const detailId = useId();
  if (sources.length === 0) return <EmptyLine text="No sources yet." />;
  const statuses = sources.map((s) => statusOf(s.meta));
  const ok = statuses.filter((x) => x === "ok").length;
  const on = statuses.filter((x) => x !== "off").length;
  const broken = statuses.filter((x) => x === "error" || x === "retrying").length;
  const open = sources.find((s) => s.id === openId) ?? null;
  return (
    <div>
      <div className="flex items-center gap-4 px-4 py-4">
        <div className="relative shrink-0">
          <div className="ring" style={{ "--p": Math.round((ok / sources.length) * 100) } as React.CSSProperties} />
          <span className="font-display tabular absolute inset-0 flex items-center justify-center text-[17px] font-bold">
            {ok}/{sources.length}
          </span>
        </div>
        <div className="min-w-0">
          <p className="font-display text-[19px] font-semibold leading-tight tracking-[-0.015em]">
            {broken ? `${broken} need${broken === 1 ? "s" : ""} attention` : ok === sources.length ? "All sources healthy" : `${ok} healthy`}
          </p>
          <p className="mt-0.5 text-[13px] text-muted">
            {on} of {sources.length} on · from each source&apos;s last sync
          </p>
        </div>
      </div>
      <ul aria-label="Sources" className="stagger grid grid-cols-2 gap-2.5 px-3 pb-3 min-[640px]:grid-cols-3">
        {sources.map((s, i) => {
          const st = statuses[i];
          const src = sourceOf(s);
          const Icon = SOURCE_ICON[src] ?? Plug;
          const isOpen = s.id === openId;
          return (
            <li key={s.id} className="min-w-0" data-item-id={s.id} style={{ "--i": i } as React.CSSProperties}>
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={detailId}
                onClick={() => setOpenId(isOpen ? null : s.id)}
                className={`press flex h-full min-h-[118px] w-full flex-col justify-between gap-3 rounded-[18px] border border-line bg-raised p-3.5 text-left backdrop-blur-xl ${STATUS_GLOW[st]} ${isOpen ? "rail-active" : "hover:border-line-strong"}`}
              >
                <span className="flex w-full items-start justify-between gap-2">
                  <span aria-hidden className="src-tile size-10 rounded-[13px]" data-src={src}>
                    <Icon className="size-[17px]" />
                    <span className="status-dot" data-status={st} />
                  </span>
                  <span className={`text-right text-[11.5px] font-semibold leading-tight ${STATUS_TEXT[st]}`}>{STATUS_LABEL[st]}</span>
                </span>
                <span className="block min-w-0">
                  <span className="font-display block truncate text-[15.5px] font-semibold tracking-[-0.01em]">{s.title}</span>
                  {s.meta && <span className="meta block truncate text-muted">{s.meta}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <div id={detailId} role={open ? "region" : undefined} aria-label={open ? `${open.title} details` : undefined}>
        {open && (
          <div className="animate-rise border-t border-line pt-3">
            <ItemDescription item={open} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const status = useLoad<SettingsStatus>("/api/settings/status");
  const me = useLoad<Me>("/api/auth/me");
  const dismissed = useLoad<ItemOut[]>("/api/items/dismissed");
  const briefs = useLoad<ItemOut[]>("/api/briefs");
  const devices = useLoad<DeviceOut[]>("/api/devices");
  const toast = useToast();
  const router = useRouter();
  const [newToken, setNewToken] = useState<string | null>(null);
  const [pushLine, setPushLine] = useState<string | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [showDelete, setShowDelete] = useState(false);

  async function enableNotifications() {
    try {
      if (!("Notification" in window) || !("serviceWorker" in navigator)) {
        setPushLine("This browser does not support notifications.");
        return;
      }
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        setPushLine("Notifications are blocked in this browser.");
        return;
      }
      await registerSw();
      const reg = await navigator.serviceWorker.ready;
      const { key } = await api.get<{ key?: string; vapid_public_key?: string }>("/api/push/vapid-public-key").then((r) => ({ key: r.key ?? r.vapid_public_key }));
      if (!key) {
        setPushLine("Push is not configured on the server.");
        return;
      }
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToUint8(key) });
      const json = sub.toJSON();
      await api.post("/api/push/subscribe", {
        endpoint: json.endpoint,
        keys: json.keys,
        device_label: /Mobi|Android|iPhone/i.test(navigator.userAgent) ? "Phone" : "Laptop",
      });
      setPushLine("Notifications are on for this device.");
      toast({ text: "Notifications on", tone: "success" });
    } catch (e) {
      setPushLine(e instanceof Error && !(e as { status?: number }).status ? "Could not turn on notifications." : errorText(e));
    }
  }

  const ai = status.data?.ai;
  const sources = status.data?.sources ?? [];
  const onCount = sources.filter((s) => statusOf(s.meta) !== "off").length;
  const brokenCount = sources.filter((s) => ["error", "retrying"].includes(statusOf(s.meta))).length;
  const deviceList = Array.isArray(devices.data) ? devices.data : [];
  const models = ai?.models
    ? typeof ai.models === "string"
      ? ai.models
      : Array.isArray(ai.models)
        ? ai.models.join(", ")
        : Object.entries(ai.models).map(([k, v]) => `${k}: ${v}`).join(", ")
    : null;

  return (
    <>
      <div className="pb-2.5 pt-2 md:pt-0">
        <CommandBox />
      </div>
      <PageHeader title="Settings" eyebrow="Control room" />

      <Group
        title="Connected sources"
        count={status.data ? sources.length : undefined}
        aside={
          status.data && sources.length > 0 ? (
            <span className={`pb-0.5 text-[12.5px] ${brokenCount ? "font-medium text-danger" : "text-muted"}`}>
              {brokenCount ? `${brokenCount} need attention` : `${onCount} of ${sources.length} on`}
            </span>
          ) : null
        }
      >
        {status.error && <ErrorLine text={status.error} onRetry={status.load} />}
        {!status.data && !status.error && <SkeletonRows count={4} />}
        {status.data && <SourceHealth sources={sources} />}
      </Group>

      <Group title="Account">
        <SettingRow
          icon={<UserRound className="size-4" />}
          src={me.data?.google_connected ? "drive" : "none"}
          status={me.data ? (me.data.google_connected ? "ok" : "off") : undefined}
          title="Google"
          meta={me.data ? (me.data.google_connected ? `Connected as ${me.data.email ?? "you"}` : "Not connected") : "Checking…"}
        >
          {me.data?.google_connected ? (
            <button
              type="button"
              className="btn"
              onClick={async () => {
                try {
                  await api.post("/api/auth/disconnect-google");
                  await me.load();
                } catch (e) {
                  toast({ text: errorText(e) });
                }
              }}
            >
              Disconnect
            </button>
          ) : (
            <a href="/api/auth/login" className="btn btn-primary">
              Connect Google
            </a>
          )}
        </SettingRow>
      </Group>

      <Group title="Laptop helper" count={devices.data ? deviceList.length : undefined}>
        {devices.error && <ErrorLine text={devices.error} onRetry={devices.load} />}
        <ul className="rows">
          {deviceList.map((d) => (
            <li key={d.id} className="relative">
              <SettingRow icon={<Laptop className="size-4" />} src="laptop" status={d.revoked ? "off" : "ok"} title={d.label} meta={d.revoked ? "Revoked" : null}>
                {!d.revoked && (
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={async () => {
                      try {
                        await api.post(`/api/devices/${d.id}/revoke`);
                        await devices.load();
                      } catch (e) {
                        toast({ text: errorText(e) });
                      }
                    }}
                  >
                    Revoke
                  </button>
                )}
              </SettingRow>
            </li>
          ))}
        </ul>
        <div className={deviceList.length ? "border-t border-line" : ""}>
          <SettingRow icon={<KeyRound className="size-4" />} title="New device token" meta="For the laptop helper. Shown once.">
            <button
              type="button"
              className="btn"
              onClick={async () => {
                try {
                  const r = await api.post<{ token: string }>("/api/devices", { label: "Laptop" });
                  setNewToken(r.token);
                  toast({ text: "Device token created", tone: "success" });
                  await devices.load();
                } catch (e) {
                  toast({ text: errorText(e) });
                }
              }}
            >
              Create
            </button>
          </SettingRow>
          {newToken && (
            <div className="space-y-1.5 px-3.5 pb-3.5 text-sm">
              <p className="text-muted">Shown once. Paste it into the laptop helper.</p>
              <div className="flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-[var(--radius-sm)] border border-line bg-sunken px-3 py-2.5 font-mono text-[13px]">{newToken}</code>
                <button type="button" className="btn" onClick={() => void navigator.clipboard.writeText(newToken)}>
                  Copy
                </button>
              </div>
            </div>
          )}
        </div>
      </Group>

      <Group title="Notifications">
        <SettingRow icon={<Bell className="size-4" />} src="nexus" title="Deadline alerts and daily brief" meta="Phones need the app on HTTPS for push.">
          <button type="button" className="btn btn-primary" onClick={() => void enableNotifications()}>
            Enable
          </button>
          <button
            type="button"
            className="btn"
            onClick={async () => {
              try {
                const r = await api.post<{ devices: number; error?: string | null }>("/api/push/test");
                setPushLine(r.error ? `Test failed: ${r.error}` : `Sent to ${r.devices} device${r.devices === 1 ? "" : "s"}.`);
              } catch (e) {
                setPushLine(errorText(e));
              }
            }}
          >
            Send test
          </button>
        </SettingRow>
        {pushLine && (
          <p role="status" className="border-t border-line px-3.5 py-3 text-sm">
            {pushLine}
          </p>
        )}
      </Group>

      <Group title="AI">
        <div className="flex items-start gap-3 px-3.5 py-3.5">
          <span aria-hidden className="src-tile" data-src="calendar">
            <Bot className="size-4" />
          </span>
          <dl className="grid min-w-0 flex-1 grid-cols-[minmax(4.5rem,max-content)_minmax(0,1fr)] gap-x-5 gap-y-2 pt-1 text-[14px]">
            <dt className="text-[12.5px] text-muted">Provider</dt>
            <dd className="min-w-0 break-words">{ai?.provider ?? "Unknown"}</dd>
            <dt className="text-[12.5px] text-muted">Policy</dt>
            <dd className="min-w-0 break-words">{ai?.policy ?? "Unknown"}</dd>
            {models && (
              <>
                <dt className="text-[12.5px] text-muted">Models</dt>
                <dd className="min-w-0 break-words">{models}</dd>
              </>
            )}
          </dl>
        </div>
        {ai?.policy && /block|free/i.test(ai.policy) && (
          <p className="flex items-start gap-2 border-t border-line bg-warning-soft px-4 py-3 text-[13.5px] font-medium text-warning">
            <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
            Personal data is not sent to the AI because the key is free tier.
          </p>
        )}
      </Group>

      <Group title="Past briefs" count={Array.isArray(briefs.data) ? briefs.data.length : undefined}>
        {briefs.error && <ErrorLine text={briefs.error} onRetry={briefs.load} />}
        {!briefs.data && !briefs.error && <SkeletonRows count={2} />}
        {briefs.data && <ItemList items={briefs.data} emptyText="No briefs yet." label="Briefs" />}
      </Group>

      <Group title="Deleted items" count={Array.isArray(dismissed.data) ? dismissed.data.length : undefined}>
        {dismissed.error && <ErrorLine text={dismissed.error} onRetry={dismissed.load} />}
        {Array.isArray(dismissed.data) && (
          <ul className="rows" aria-label="Deleted items">
            {dismissed.data.length === 0 && (
              <li>
                <EmptyLine text="No deleted items." />
              </li>
            )}
            {dismissed.data.map((it) => (
              <li key={it.id} className="relative flex min-h-[var(--row-min)] items-center gap-3 px-3.5 text-[15px]">
                <span className="min-w-0 flex-1 truncate text-muted">{it.title}</span>
                {it.restore_url && (
                  <button
                    type="button"
                    className="btn"
                    onClick={async () => {
                      try {
                        await api.post(it.restore_url!);
                        await dismissed.load();
                        toast({ text: "Restored" });
                      } catch (e) {
                        toast({ text: errorText(e) });
                      }
                    }}
                  >
                    <RotateCcw aria-hidden className="size-3.5" /> Restore
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Group>

      <section aria-label="Your data">
        <SectionHeading>Your data</SectionHeading>
        <div className="panel overflow-clip border-[color-mix(in_oklab,var(--danger)_30%,var(--border))] shadow-[inset_0_1px_0_var(--glass-highlight),0_18px_40px_-26px_var(--danger)]">
          {!showDelete ? (
            <SettingRow icon={<ShieldAlert className="size-4" />} title="Delete all my data" meta="Your sources are never touched.">
              <button type="button" className="btn btn-danger" onClick={() => setShowDelete(true)}>
                Delete…
              </button>
            </SettingRow>
          ) : (
            <div role="dialog" aria-label="Delete all my data" className="space-y-3 p-4 text-sm">
              <p className="font-display text-[24px] font-bold leading-tight text-danger">Delete everything?</p>
              <p className="text-muted">This wipes everything stored by this app, revokes Google access and signs you out. Your Gmail, Drive and Nexus are not touched.</p>
              <label className="block text-[12.5px] font-medium text-muted">
                Type DELETE to confirm
                <input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} className="field mt-1.5" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={confirmText !== "DELETE"}
                  className="btn btn-solid-danger"
                  onClick={async () => {
                    try {
                      await api.post("/api/settings/delete-all", { confirm: "DELETE" });
                      router.replace("/login");
                    } catch (e) {
                      toast({ text: errorText(e) });
                    }
                  }}
                >
                  Delete everything
                </button>
                <button type="button" className="btn" onClick={() => { setShowDelete(false); setConfirmText(""); }}>
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
