"use client";
/**
 * Settings: connected sources, Google connection, laptop helper devices, notifications, AI policy,
 * past briefs, deleted items and "Delete all my data" (requires typing DELETE).
 */
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, errorText } from "@/lib/api";
import type { DeviceOut, ItemOut, Me, SettingsStatus } from "@/lib/types";
import { CommandBox } from "@/components/CommandBox";
import { ItemList } from "@/components/ItemList";
import { ErrorLine, SectionHeading, SkeletonRows } from "@/components/States";
import { registerSw } from "@/components/SwRegister";
import { useToast } from "@/components/Toast";

const btn = "min-h-11 rounded-[var(--radius-sm)] border border-line px-4 text-sm hover:bg-sunken";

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
    } catch (e) {
      setPushLine(e instanceof Error && !(e as { status?: number }).status ? "Could not turn on notifications." : errorText(e));
    }
  }

  const ai = status.data?.ai;

  return (
    <>
      <div className="pb-2 pt-2 md:pt-0">
        <CommandBox />
      </div>
      <h1 className="px-3 pt-3 text-lg font-semibold tracking-tight">Settings</h1>

      <SectionHeading>Connected sources</SectionHeading>
      {status.error && <ErrorLine text={status.error} onRetry={status.load} />}
      {!status.data && !status.error && <SkeletonRows count={4} />}
      {status.data && <ItemList items={status.data.sources} emptyText="No sources yet." label="Sources" />}

      <SectionHeading>Google</SectionHeading>
      <div className="flex flex-wrap items-center gap-2 px-3">
        <span className="flex-1 text-sm text-muted">
          {me.data?.google_connected ? `Connected as ${me.data.email ?? "you"}` : "Not connected"}
        </span>
        {me.data?.google_connected ? (
          <button
            type="button"
            className={btn}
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
          <a href="/api/auth/login" className={`${btn} inline-flex items-center`}>
            Connect Google
          </a>
        )}
      </div>

      <SectionHeading>Laptop helper</SectionHeading>
      {devices.error && <ErrorLine text={devices.error} onRetry={devices.load} />}
      <ul className="divide-y divide-line">
        {(Array.isArray(devices.data) ? devices.data : []).map((d) => (
          <li key={d.id} className="flex min-h-[var(--row-min)] items-center gap-2 px-3 text-sm">
            <span className="min-w-0 flex-1 truncate">{d.label}</span>
            {d.revoked ? (
              <span className="text-muted">Revoked</span>
            ) : (
              <button
                type="button"
                className={btn}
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
          </li>
        ))}
      </ul>
      <div className="px-3 pt-2">
        <button
          type="button"
          className={btn}
          onClick={async () => {
            try {
              const r = await api.post<{ token: string }>("/api/devices", { label: "Laptop" });
              setNewToken(r.token);
              await devices.load();
            } catch (e) {
              toast({ text: errorText(e) });
            }
          }}
        >
          New device token
        </button>
        {newToken && (
          <div className="mt-2 space-y-1 text-sm">
            <p className="text-muted">Shown once. Paste it into the laptop helper.</p>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate rounded-[var(--radius-sm)] bg-sunken px-2 py-2 font-mono text-[13px]">{newToken}</code>
              <button type="button" className={btn} onClick={() => void navigator.clipboard.writeText(newToken)}>
                Copy
              </button>
            </div>
          </div>
        )}
      </div>

      <SectionHeading>Notifications</SectionHeading>
      <div className="flex flex-wrap gap-2 px-3">
        <button type="button" className={btn} onClick={() => void enableNotifications()}>
          Enable notifications
        </button>
        <button
          type="button"
          className={btn}
          onClick={async () => {
            try {
              const r = await api.post<{ devices: number; error?: string | null }>("/api/push/test");
              setPushLine(r.error ? `Test failed: ${r.error}` : `Sent to ${r.devices} device${r.devices === 1 ? "" : "s"}.`);
            } catch (e) {
              setPushLine(errorText(e));
            }
          }}
        >
          Send test notification
        </button>
      </div>
      {pushLine && <p role="status" className="px-3 pt-2 text-sm">{pushLine}</p>}
      <p className="px-3 pt-2 text-[13px] text-muted">Phones need the app on HTTPS for push notifications.</p>

      <SectionHeading>AI</SectionHeading>
      <div className="space-y-1 px-3 text-sm">
        <p>
          <span className="text-muted">Provider </span>
          {ai?.provider ?? "Unknown"}
        </p>
        <p>
          <span className="text-muted">Policy </span>
          {ai?.policy ?? "Unknown"}
        </p>
        {ai?.models && (
          <p className="break-words">
            <span className="text-muted">Models </span>
            {typeof ai.models === "string" ? ai.models : Array.isArray(ai.models) ? ai.models.join(", ") : Object.entries(ai.models).map(([k, v]) => `${k}: ${v}`).join(", ")}
          </p>
        )}
        {ai?.policy && /block|free/i.test(ai.policy) && (
          <p className="text-warning">Personal data is not sent to the AI because the key is free tier.</p>
        )}
      </div>

      <SectionHeading>Past briefs</SectionHeading>
      {briefs.error && <ErrorLine text={briefs.error} onRetry={briefs.load} />}
      {briefs.data && <ItemList items={briefs.data} emptyText="No briefs yet." label="Briefs" />}

      <SectionHeading>Deleted items</SectionHeading>
      {dismissed.error && <ErrorLine text={dismissed.error} onRetry={dismissed.load} />}
      {Array.isArray(dismissed.data) && (
        <ul className="divide-y divide-line" aria-label="Deleted items">
          {dismissed.data.length === 0 && <li className="px-3 py-3 text-sm text-muted">Nothing deleted.</li>}
          {dismissed.data.map((it) => (
            <li key={it.id} className="flex min-h-[var(--row-min)] items-center gap-2 px-3 text-sm">
              <span className="min-w-0 flex-1 truncate">{it.title}</span>
              {it.restore_url && (
                <button
                  type="button"
                  className={btn}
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
                  Restore
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      <SectionHeading>Your data</SectionHeading>
      <div className="px-3 pb-4">
        {!showDelete ? (
          <button type="button" className={`${btn} text-danger`} onClick={() => setShowDelete(true)}>
            Delete all my data
          </button>
        ) : (
          <div role="dialog" aria-label="Delete all my data" className="space-y-2 rounded-[var(--radius-md)] border border-danger p-3 text-sm">
            <p>This wipes everything stored by this app, revokes Google access and signs you out. Your Gmail, Drive and Nexus are not touched.</p>
            <label className="block text-[13px] text-muted">
              Type DELETE to confirm
              <input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} className="mt-1 block min-h-11 w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-[15px] text-text" />
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={confirmText !== "DELETE"}
                className="min-h-11 rounded-[var(--radius-sm)] bg-danger px-4 font-semibold text-surface disabled:opacity-50"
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
              <button type="button" className={btn} onClick={() => { setShowDelete(false); setConfirmText(""); }}>
                Cancel
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
