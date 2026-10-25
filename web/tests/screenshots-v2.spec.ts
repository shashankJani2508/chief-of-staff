/**
 * v2 visual verification: /today, /find, /revise, /tools, /settings at 390x844 and 1440x900 in dark
 * and light, written to ../docs/screenshots/v2-<page>-<WxH>-<scheme>.png. Mocked API only (fixture
 * data below), with the clock fixed at Mon 26 Oct 2026, 10:20 AM IST so the timeline is stable.
 * Run against a production build: `npx next start -p 3100`, then `npx playwright test screenshots-v2`.
 */
import { expect, test, type Page } from "@playwright/test";
import { mockApi } from "./mocks";

const NOW = new Date("2026-10-26T04:50:00Z"); // 10:20 IST
const OUT = "../docs/screenshots";

const it = (id: string, kind: string, title: string, meta: string, due_at: string | null, extra: Record<string, unknown> = {}) => ({
  id,
  kind,
  title,
  meta,
  due_at,
  dismiss_url: `/api/items/${id}/dismiss`,
  restore_url: `/api/items/${id}/restore`,
  description: { fields: [], quotes: [], links: [], tags: [], history: [], actions: [] },
  ...extra,
});

const TODAY = {
  sections: [
    {
      key: "overdue",
      title: "Overdue",
      tone: "warning",
      items: [
        it("d1", "deadline", "FSA case write-up", "Yesterday · 5:00 PM", "2026-10-25T11:30:00Z", {
          overdue: true,
          description: {
            fields: [
              { label: "Course", value: "Financial Statement Analysis" },
              { label: "Source", value: "Nexus" },
            ],
            quotes: [],
            links: [{ label: "Open on Nexus", url: "https://example.test/nexus" }],
            tags: ["fsa", "term-2"],
            history: [{ at: "2026-10-20T05:00:00Z", text: "First seen" }],
            actions: [{ label: "Block 2 hours", command: "block 2 hours today for FSA" }],
          },
        }),
      ],
    },
    {
      key: "today",
      title: "Today",
      items: [
        it("e0", "event", "Strategy seminar", "9:00 AM", "2026-10-26T03:30:00Z"),
        it("e1", "event", "Marketing lecture", "11:00 AM", "2026-10-26T05:30:00Z"),
        it("m1", "meeting", "Placement prep with Riya", "1:30 PM", "2026-10-26T08:00:00Z"),
        it("t1", "task", "Call the placement cell about the Unilever shortlist and CV review", "4:00 PM", "2026-10-26T10:30:00Z", { changed: true }),
        it("d3", "deadline", "Corporate Finance problem set 3", "7:00 PM", "2026-10-26T13:30:00Z"),
      ],
    },
    {
      key: "coming_up",
      title: "Coming up",
      items: [
        it("d2", "deadline", "Operations quiz", "Fri · 5:00 PM", "2026-10-30T11:30:00Z"),
        it("d4", "deadline", "HR case reflection", "Sat · 11:59 PM", "2026-10-31T18:29:00Z"),
      ],
    },
  ],
  synced_at: "2026-10-26T04:45:00Z",
};

const FIND_ITEMS = {
  intent: "find",
  result: {
    type: "items",
    items: [
      it("f1", "file", "Shashank_Jani_CV_Oct2026.pdf", "2 days ago", null, {
        description: {
          fields: [
            { label: "Source", value: "Google Drive" },
            { label: "Folder", value: "Placements / CV" },
          ],
          quotes: [{ text: "Led a 6-person team to cut onboarding time by 32% across three plants.", doc_title: "Shashank_Jani_CV_Oct2026.pdf", location: "Page 1", link: "https://example.test/cv" }],
          links: [{ label: "Open in Drive", url: "https://example.test/cv" }],
          tags: ["cv", "placements"],
          history: [],
          actions: [],
        },
      }),
      it("f2", "email", "Re: CV review slots this week", "Mon", null, {
        description: {
          fields: [
            { label: "From", value: "Placement Cell" },
            { label: "Source", value: "Gmail" },
          ],
          quotes: [{ text: "Please share your updated CV by Wednesday 6 PM so we can schedule the review.", doc_title: "Re: CV review slots this week", location: "Email · 24 Oct", link: "https://example.test/mail" }],
          links: [],
          tags: [],
          history: [],
          actions: [{ label: "Draft a reply", command: "draft a reply to the placement cell" }],
        },
      }),
      it("f3", "file", "CV_template_MESA.docx", "Sep 12", null, { description: { fields: [{ label: "Source", value: "Laptop" }], quotes: [], links: [], tags: [], history: [], actions: [] } }),
      it("f4", "note", "CV bullet ideas", "Oct 3", null, { description: { fields: [{ label: "Source", value: "Google Keep" }], quotes: [], links: [], tags: [], history: [], actions: [] } }),
      it("f5", "meeting", "Career coach: CV feedback", "Oct 18", null, { description: { fields: [{ label: "Source", value: "Granola" }], quotes: [], links: [], tags: [], history: [], actions: [] } }),
    ],
  },
};

const CATALOGUE = {
  terms: [
    {
      term: "Term 2",
      courses: [
        { id: 1, name: "Financial Statement Analysis", aliases: ["FSA"], count: 42 },
        { id: 2, name: "Corporate Finance", aliases: ["CF"], count: 31 },
        { id: 3, name: "Marketing Management", aliases: ["MM"], count: 27 },
        { id: 4, name: "Operations Management", aliases: ["OPS"], count: 18 },
        { id: 5, name: "Organisational Behaviour", aliases: ["OB"], count: 22 },
        { id: 6, name: "Business Strategy", aliases: [], count: 9 },
      ],
    },
    { term: "Term 1", courses: [{ id: 7, name: "Managerial Economics", aliases: ["ME"], count: 35 }] },
  ],
};

const TOOLS = [
  ["t_nexus", "Nexus portal"],
  ["t_mail", "MESA Mail"],
  ["t_lib", "Library e-resources"],
  ["t_cases", "HBP case store"],
  ["t_lms", "Canvas LMS"],
  ["t_chat", "Placement tracker"],
  ["t_cal", "Timetable"],
].map(([id, title]) => ({ id, kind: "tool", title, dismiss_url: `/api/items/${id}/dismiss`, restore_url: `/api/items/${id}/restore`, description: { links: [{ label: title, url: "https://example.test/" + id }] } }));

const DRAFTS = [{ id: "draft_1", kind: "draft", title: "Re: CV review slots this week", meta: "Today" }];

const SOURCES = [
  { id: "src_nexus", kind: "source", title: "Nexus", meta: "Synced 10:15 AM" },
  { id: "src_gmail", kind: "source", title: "Gmail", meta: "Synced 10:12 AM" },
  { id: "src_drive", kind: "source", title: "Google Drive", meta: "Synced 10:05 AM" },
  { id: "src_cal", kind: "source", title: "Google Calendar", meta: "Syncing now" },
  { id: "src_granola", kind: "source", title: "Granola", meta: "Failed at 07:55, retrying" },
  { id: "src_keep", kind: "source", title: "Google Keep", meta: "Off" },
  { id: "src_laptop", kind: "source", title: "Laptop folders", meta: "Synced 9:40 AM" },
];

async function setup(page: Page, scheme: "light" | "dark", w: number, h: number) {
  await page.clock.setFixedTime(NOW);
  await mockApi(page, {
    "/api/today": TODAY,
    "/api/command": FIND_ITEMS,
    "/api/revise/catalogue": CATALOGUE,
    "/api/tools": TOOLS,
    "/api/drafts": DRAFTS,
    "/api/find/recent": ["my CV", "FSA ratios formula", "what's due this week"],
    "/api/settings/status": { sources: SOURCES, ai: { provider: "gemini", policy: "free tier: personal data blocked", models: { router: "gemini-flash" } } },
    "/api/devices": [{ id: 1, label: "Laptop", created_at: "2026-10-01T00:00:00Z" }],
    "/api/briefs": [{ id: "b1", kind: "brief", title: "Brief · Mon 26 Oct", meta: "8:00 AM" }],
  });
  await page.emulateMedia({ colorScheme: scheme });
  await page.setViewportSize({ width: w, height: h });
}

async function settle(page: Page) {
  await page.waitForTimeout(1100); // let the one-time entrance + count-up animations finish
  const overflow = await page.evaluate(() => document.scrollingElement!.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

for (const scheme of ["dark", "light"] as const) {
  for (const [w, h] of [
    [390, 844],
    [1440, 900],
  ] as const) {
    const tag = `${w}x${h}-${scheme}`;

    test(`v2 today ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/today");
      await page.getByTestId("next-up").waitFor();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-today-${tag}.png` });
      await page.locator('[data-item-id="d1"] button[aria-expanded]').click();
      await page.waitForTimeout(600);
      await page.screenshot({ path: `${OUT}/v2-today-full-${tag}.png`, fullPage: true });
    });

    test(`v2 find ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/find");
      await page.locator(".find-hint").waitFor();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-find-empty-${tag}.png` });
      await page.getByTestId("command-box").fill("my CV");
      await page.keyboard.press("Enter");
      await page.getByText("Shashank_Jani_CV_Oct2026.pdf").waitFor();
      await page.locator('[data-item-id="f2"] button[aria-expanded]').click();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-find-${tag}.png` });
    });

    test(`v2 palette ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/today");
      await page.getByTestId("next-up").waitFor();
      await page.keyboard.press("Control+k");
      await page.getByTestId("command-palette").waitFor();
      await page.waitForTimeout(500);
      await page.keyboard.press("ArrowDown");
      await page.screenshot({ path: `${OUT}/v2-palette-${tag}.png` });
    });

    test(`v2 revise ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/revise");
      await page.getByText("Corporate Finance").waitFor();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-revise-${tag}.png` });
    });

    test(`v2 tools ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/tools");
      await page.getByText("Library e-resources").waitFor();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-tools-${tag}.png` });
    });

    test(`v2 settings ${tag}`, async ({ page }) => {
      await setup(page, scheme, w, h);
      await page.goto("/settings");
      await page.getByText("Laptop folders").waitFor();
      await settle(page);
      await page.screenshot({ path: `${OUT}/v2-settings-${tag}.png` });
    });
  }
}
