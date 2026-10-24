import type { Page } from "@playwright/test";

export const TODAY = {
  sections: [
    {
      key: "overdue",
      title: "Overdue",
      tone: "warning",
      items: [
        { id: "d1", kind: "deadline", title: "FSA case write-up", meta: "Yesterday · 5:00 PM", overdue: true, fixture: true, dismiss_url: "/api/items/d1/dismiss", restore_url: "/api/items/d1/restore", description: { fields: [{ label: "Course", value: "Financial Statement Analysis" }], quotes: [], links: [{ label: "Open on Nexus", url: "https://example.test/nexus" }], tags: ["fsa"], history: [{ at: "2026-10-20T05:00:00Z", text: "First seen" }], note: null, actions: [] } },
      ],
    },
    {
      key: "today",
      title: "Today",
      items: [
        { id: "e1", kind: "event", title: "Marketing lecture", meta: "11:00 AM", dismiss_url: "/api/items/e1/dismiss", restore_url: "/api/items/e1/restore", description: { fields: [{ label: "Where", value: "Room 2" }] } },
        { id: "t1", kind: "task", title: "Call the placement cell about the Unilever shortlist and CV review", meta: "4:00 PM", changed: true, dismiss_url: "/api/items/t1/dismiss", restore_url: "/api/items/t1/restore" },
      ],
    },
    { key: "coming_up", title: "Coming up", items: [{ id: "d2", kind: "deadline", title: "Ops quiz", meta: "Fri · 5:00 PM", dismiss_url: "/api/items/d2/dismiss", restore_url: "/api/items/d2/restore" }] },
  ],
  synced_at: "2026-10-24T02:30:00Z",
};

export async function mockApi(page: Page, overrides: Record<string, unknown> = {}) {
  const calls: { url: string; body: unknown }[] = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    let body: unknown = null;
    try {
      body = req.postDataJSON();
    } catch {
      body = null;
    }
    calls.push({ url: path, body });
    const table: Record<string, unknown> = {
      "/api/auth/me": { signed_in: true, email: "me@example.test", google_connected: true, scopes: [], dev_login_available: true },
      "/api/today": TODAY,
      "/api/find/recent": [],
      "/api/tools": [],
      "/api/drafts": [],
      "/api/settings/status": { sources: [{ id: "src_drive", kind: "source", title: "Google Drive", meta: "Synced 7:55 AM" }], ai: { provider: "gemini", policy: "free tier: personal data blocked" } },
      "/api/items/dismissed": [],
      "/api/briefs": [],
      "/api/devices": [],
      "/api/command": { intent: "message", result: { type: "message", text: "ok" } },
      ...overrides,
    };
    const hit = table[path];
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(hit ?? { ok: true }) });
  });
  return calls;
}
